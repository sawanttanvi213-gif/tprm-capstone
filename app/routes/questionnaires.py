from flask import Blueprint, abort, jsonify, render_template, request

from app import risk
from app.auth import RISK_MANAGER, restrict_blueprint
from app.db import execute, query_all, query_one, transaction

questionnaires_bp = Blueprint("questionnaires", __name__)
restrict_blueprint(questionnaires_bp, RISK_MANAGER)

# Question types the builder offers. The codes match what the response page
# (responses/respond.html) knows how to render and store.
QUESTION_TYPES = {
    "radio": "Single choice",
    "select": "Dropdown",
    "text": "Short text",
    "textarea": "Long text",
}
# Types whose answers come from a list of QuestionOption rows
OPTION_TYPES = risk.OPTION_TYPES

# Column sizes from database/schema.sql
MAX_NAME_LENGTH = 150
MAX_OPTION_LENGTH = 255


# --- Questionnaire Templates page ---
@questionnaires_bp.route("/")
def list_templates():
    return render_template("questionnaires/list.html")


# --- Questionnaire Builder pages ---
@questionnaires_bp.route("/builder")
def new_template():
    return _render_builder(None)


@questionnaires_bp.route("/<int:template_id>/builder")
def edit_template(template_id):
    if not query_one(
        "SELECT template_id FROM QuestionnaireTemplate WHERE template_id = %s", (template_id,)
    ):
        abort(404)
    return _render_builder(template_id)


def _render_builder(template_id):
    return render_template(
        "questionnaires/builder.html",
        template_id=template_id,
        question_types=list(QUESTION_TYPES.items()),
        option_types=OPTION_TYPES,
        default_thresholds={
            "medium": risk.DEFAULT_MEDIUM_THRESHOLD,
            "high": risk.DEFAULT_HIGH_THRESHOLD,
        },
    )


# --- Read templates (R in CRUD) ---
@questionnaires_bp.route("/api/templates", methods=["GET"])
def get_templates():
    templates = query_all(
        "SELECT t.template_id, t.template_name, t.description, t.version, t.status, t.created_date, "
        "       (SELECT COUNT(*) FROM Question q "
        "        JOIN Section s ON s.section_id = q.section_id "
        "        WHERE s.template_id = t.template_id AND q.active_status = 'Active') AS question_count, "
        "       (SELECT COUNT(*) FROM QuestionnaireInstance qi "
        "        WHERE qi.template_id = t.template_id) AS assigned_count "
        "FROM QuestionnaireTemplate t ORDER BY t.created_date DESC"
    )
    for template in templates:
        template["scoring_ready"] = not risk.template_scoring_errors(template["template_id"])
    return jsonify(templates)


# --- Read one template with its sections, questions, and options ---
@questionnaires_bp.route("/api/templates/<int:template_id>", methods=["GET"])
def get_template(template_id):
    template = query_one(
        "SELECT template_id, template_name, description, version, status, "
        "       medium_threshold, high_threshold "
        "FROM QuestionnaireTemplate WHERE template_id = %s",
        (template_id,),
    )
    if not template:
        return jsonify(error="Template not found"), 404

    for key in ("medium_threshold", "high_threshold"):
        template[key] = risk._num(template[key])

    template["assigned_count"] = query_one(
        "SELECT COUNT(*) AS n FROM QuestionnaireInstance WHERE template_id = %s", (template_id,)
    )["n"]
    template["sections"] = risk.load_structure(template_id)
    template["scoring_errors"] = risk.scoring_errors(
        template["sections"], template["medium_threshold"], template["high_threshold"]
    )
    return jsonify(template)


# --- Create template (C in CRUD) ---
# Accepts just { template_name, description } or the full builder payload
# with "sections" -> "questions" -> "options".
@questionnaires_bp.route("/api/templates", methods=["POST"])
def add_template():
    if not request.is_json:
        return jsonify(error="Invalid submission"), 400

    template, error = _parse_template(request.get_json())
    if error:
        return jsonify(error=error), 400

    with transaction() as cur:
        cur.execute(
            "INSERT INTO QuestionnaireTemplate "
            "(template_name, description, medium_threshold, high_threshold) "
            "VALUES (%s, %s, %s, %s)",
            (
                template["template_name"],
                template["description"],
                template["medium_threshold"],
                template["high_threshold"],
            ),
        )
        new_id = cur.lastrowid
        _write_structure(cur, new_id, template["sections"])

    return jsonify(message="Template created", template_id=new_id), 201


# --- Update template (U in CRUD) ---
# Replaces the template's details and its whole section/question/option tree.
# Only allowed while the template has never been assigned: responses and
# review comments point at specific question and option rows.
@questionnaires_bp.route("/api/templates/<int:template_id>", methods=["PUT"])
def update_template(template_id):
    if not request.is_json:
        return jsonify(error="Invalid submission"), 400

    template, error = _parse_template(request.get_json())
    if error:
        return jsonify(error=error), 400

    with transaction() as cur:
        # Lock the template row so it can't be assigned while we rewrite it
        cur.execute(
            "SELECT template_id FROM QuestionnaireTemplate WHERE template_id = %s FOR UPDATE",
            (template_id,),
        )
        if not cur.fetchone():
            return jsonify(error="Template not found"), 404

        cur.execute(
            "SELECT COUNT(*) AS n FROM QuestionnaireInstance WHERE template_id = %s",
            (template_id,),
        )
        if cur.fetchone()["n"]:
            return jsonify(
                error="This template has already been assigned, so it can't be edited. "
                "Create a new version instead."
            ), 409

        cur.execute(
            "UPDATE QuestionnaireTemplate SET template_name = %s, description = %s, "
            "medium_threshold = %s, high_threshold = %s "
            "WHERE template_id = %s",
            (
                template["template_name"],
                template["description"],
                template["medium_threshold"],
                template["high_threshold"],
                template_id,
            ),
        )
        # Questions and options are removed by ON DELETE CASCADE
        cur.execute("DELETE FROM Section WHERE template_id = %s", (template_id,))
        _write_structure(cur, template_id, template["sections"])

    return jsonify(message="Template saved", template_id=template_id)


# --- Create a new version of a template ---
# Copies the template, its scoring rules, and its active questions into a new
# Draft template that can be edited, leaving the assigned version untouched.
@questionnaires_bp.route("/api/templates/<int:template_id>/versions", methods=["POST"])
def create_template_version(template_id):
    source = query_one(
        "SELECT template_name, description, medium_threshold, high_threshold "
        "FROM QuestionnaireTemplate WHERE template_id = %s",
        (template_id,),
    )
    if not source:
        return jsonify(error="Template not found"), 404

    sections = risk.load_structure(template_id)

    with transaction() as cur:
        cur.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 AS next_version "
            "FROM QuestionnaireTemplate WHERE template_name = %s",
            (source["template_name"],),
        )
        version = cur.fetchone()["next_version"]

        cur.execute(
            "INSERT INTO QuestionnaireTemplate "
            "(template_name, description, version, medium_threshold, high_threshold) "
            "VALUES (%s, %s, %s, %s, %s)",
            (
                source["template_name"],
                source["description"],
                version,
                source["medium_threshold"],
                source["high_threshold"],
            ),
        )
        new_id = cur.lastrowid
        _write_structure(cur, new_id, sections)

    return jsonify(message=f"Version {version} created", template_id=new_id), 201


# --- Delete template (D in CRUD) ---
@questionnaires_bp.route("/api/templates/<int:template_id>", methods=["DELETE"])
def delete_template(template_id):
    if query_one(
        "SELECT instance_id FROM QuestionnaireInstance WHERE template_id = %s LIMIT 1",
        (template_id,),
    ):
        return jsonify(error="This template has been assigned, so it can't be deleted"), 409

    execute("DELETE FROM QuestionnaireTemplate WHERE template_id = %s", (template_id,))
    return jsonify(message="Template deleted")


def _write_structure(cur, template_id, sections):
    """Insert sections, questions, and options for a template, in list order."""
    for section_order, section in enumerate(sections, start=1):
        cur.execute(
            "INSERT INTO Section (template_id, section_name, description, display_order, weight) "
            "VALUES (%s, %s, %s, %s, %s)",
            (
                template_id,
                section["section_name"],
                section.get("description"),
                section_order,
                section.get("weight"),
            ),
        )
        section_id = cur.lastrowid

        for question_order, question in enumerate(section["questions"], start=1):
            cur.execute(
                "INSERT INTO Question "
                "(section_id, question_text, question_type, display_order, required, weight) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    section_id,
                    question["question_text"],
                    question["question_type"],
                    question_order,
                    question["required"],
                    question.get("weight"),
                ),
            )
            question_id = cur.lastrowid

            for option_order, option in enumerate(question["options"], start=1):
                cur.execute(
                    "INSERT INTO QuestionOption "
                    "(question_id, option_text, option_value, score_value, display_order) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (
                        question_id,
                        option["option_text"],
                        option.get("option_value"),
                        option.get("score_value"),
                        option_order,
                    ),
                )


def _parse_template(data):
    """
    Validate a builder payload. Returns (template, None) with cleaned-up
    values, or (None, error_message).
    """
    if not isinstance(data, dict):
        return None, "Invalid submission"

    name = _text(data.get("template_name"))
    if not name:
        return None, "Template name is required"
    if len(name) > MAX_NAME_LENGTH:
        return None, f"Template name must be {MAX_NAME_LENGTH} characters or fewer"

    thresholds = {}
    for key, label in (("medium_threshold", "Medium"), ("high_threshold", "High")):
        thresholds[key], error = _percent(data.get(key), f"The {label} risk tier's lowest score")
        if error:
            return None, error

    raw_sections = data.get("sections") or []
    if not isinstance(raw_sections, list):
        return None, "Invalid submission"

    sections = []
    for section_number, raw_section in enumerate(raw_sections, start=1):
        label = f"Section {section_number}"
        if not isinstance(raw_section, dict):
            return None, f"{label} is invalid"

        section_name = _text(raw_section.get("section_name"))
        if not section_name:
            return None, f"{label} needs a name"
        if len(section_name) > MAX_NAME_LENGTH:
            return None, f"{label} name must be {MAX_NAME_LENGTH} characters or fewer"

        section_weight, error = _percent(raw_section.get("weight"), f"{label} weight")
        if error:
            return None, error

        raw_questions = raw_section.get("questions") or []
        if not isinstance(raw_questions, list):
            return None, f"{label} is invalid"

        questions = []
        for question_number, raw_question in enumerate(raw_questions, start=1):
            question, error = _parse_question(
                raw_question, f"{label}, question {question_number}"
            )
            if error:
                return None, error
            questions.append(question)

        sections.append({
            "section_name": section_name,
            "description": _text(raw_section.get("description")) or None,
            "weight": section_weight,
            "questions": questions,
        })

    # Weights and tiers must be complete before a template can be saved
    errors = risk.scoring_errors(
        sections, thresholds["medium_threshold"], thresholds["high_threshold"]
    )
    if errors:
        return None, errors[0]

    return {
        "template_name": name,
        "description": _text(data.get("description")) or None,
        "sections": sections,
        **thresholds,
    }, None


def _parse_question(raw_question, label):
    """Validate one question from a builder payload. Returns (question, error_message)."""
    if not isinstance(raw_question, dict):
        return None, f"{label} is invalid"

    question_text = _text(raw_question.get("question_text"))
    if not question_text:
        return None, f"{label} needs question text"

    question_type = raw_question.get("question_type")
    if question_type not in QUESTION_TYPES:
        return None, f"{label} has an unsupported question type"

    weight, error = _percent(raw_question.get("weight"), f"{label} weight")
    if error:
        return None, error

    options = []
    if question_type in OPTION_TYPES:
        raw_options = raw_question.get("options") or []
        if not isinstance(raw_options, list):
            return None, f"{label} is invalid"

        # Each option is {option_text, score_value}; a plain string is
        # accepted as an option with no risk value.
        for option_number, raw_option in enumerate(raw_options, start=1):
            if isinstance(raw_option, dict):
                text = _text(raw_option.get("option_text"))
                score_value, error = _percent(
                    raw_option.get("score_value"), f"{label}, option {option_number} risk value"
                )
                if error:
                    return None, error
            else:
                text, score_value = _text(raw_option), None
            options.append({"option_text": text, "score_value": score_value})

        option_texts = [option["option_text"] for option in options]
        if not option_texts or not all(option_texts):
            return None, f"{label} needs at least one answer option, and options can't be blank"
        if any(len(text) > MAX_OPTION_LENGTH for text in option_texts):
            return None, f"{label} options must be {MAX_OPTION_LENGTH} characters or fewer"
        if len({text.lower() for text in option_texts}) != len(option_texts):
            return None, f"{label} has duplicate answer options"

    return {
        "question_text": question_text,
        "question_type": question_type,
        "required": bool(raw_question.get("required")),
        "weight": weight or 0,
        "options": options,
    }, None


def _percent(value, label):
    """
    A 0-100 number from the builder, rounded to 2 decimals.
    Returns (number or None if blank, error_message or None).
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, None
    if isinstance(value, bool):
        return None, f"{label} must be a number from 0 to 100"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None, f"{label} must be a number from 0 to 100"
    if not 0 <= number <= 100:
        return None, f"{label} must be between 0 and 100"
    return round(number, 2), None


def _text(value):
    """Trimmed string, or "" for anything that isn't a string."""
    return value.strip() if isinstance(value, str) else ""
