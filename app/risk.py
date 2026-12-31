"""
Weighted risk scoring (Issue #7).

The Risk Manager sets the scoring rules when building a questionnaire
template, the way a teacher weights assignment groups in Canvas:

    - Each section gets a weight: its share of the total score, in %.
      Section weights add up to 100.
    - Each question gets a weight: its share of its section, in %.
      In a section with weight > 0, question weights add up to 100.
      A question's share of the total is section % x question %.
      Weight 0 means the section or question is not scored.
    - Each answer option of a weighted choice question gets a risk value
      from 0 (no risk) to 100 (highest risk).
    - The template sets the lowest score for the Medium and High tiers.
      Low always starts at 0.

When the reviewer assesses a questionnaire:

    - Choice questions score automatically from the option chosen.
    - Text questions are scored 0-100 by the reviewer.
    - A weighted question left unanswered counts as 100 (highest risk),
      because missing information is itself a risk.

Total score = sum of (question's share of the total x question score / 100).
Higher score = riskier, from 0 to 100. The reviewer can't override it.
"""

from app import workflow
from app.db import execute, query_all, query_one


MIN_SCORE = 0
MAX_SCORE = 100

TIERS = ("Low", "Medium", "High")

# Starting thresholds offered by the builder for a new template
DEFAULT_MEDIUM_THRESHOLD = 40
DEFAULT_HIGH_THRESHOLD = 70

OPTION_TYPES = ("radio", "select")

# Weights are stored with 2 decimals, so allow for rounding when summing
TOLERANCE = 0.01

# Issue #55:
# A questionnaire must be approved before the first risk assessment.
# An already assessed questionnaire may have its score updated.
SCORABLE_STATUSES = (
    workflow.APPROVED,
    workflow.ASSESSED,
)

# Where a question's score comes from
SOURCE_OPTION = "option"        # risk value of the chosen option
SOURCE_REVIEWER = "reviewer"    # reviewer enters it (text answers)
SOURCE_UNANSWERED = "unanswered"  # counted as highest risk


class ScoreError(ValueError):
    """Raised when a score can't be calculated or saved."""


def _num(value):
    """Database decimals and builder numbers as float, keeping None."""
    return None if value is None else float(value)


def _fmt(value):
    """12.0 -> '12', 12.5 -> '12.5' for messages."""
    return f"{value:g}"


def tier_for(score, medium_threshold, high_threshold):
    """Map a 0-100 score to Low / Medium / High using a template's thresholds."""
    if score >= high_threshold:
        return "High"
    if score >= medium_threshold:
        return "Medium"
    return "Low"


def parse_score(value, label="Score"):
    """Turn form input into a 0-100 score, or raise ScoreError."""
    try:
        score = float(value)
    except (TypeError, ValueError):
        raise ScoreError(f"{label}: enter a score from {MIN_SCORE} to {MAX_SCORE}.")

    if not MIN_SCORE <= score <= MAX_SCORE:
        raise ScoreError(f"{label}: score must be between {MIN_SCORE} and {MAX_SCORE}.")

    return round(score, 2)


# =========================================================
# TEMPLATE SCORING RULES
# =========================================================

def load_structure(template_id):
    """Return a template's sections, each with its active questions and their options."""
    sections = query_all(
        "SELECT section_id, section_name, description, weight "
        "FROM Section WHERE template_id = %s "
        "ORDER BY display_order, section_id",
        (template_id,),
    )
    questions = query_all(
        "SELECT q.question_id, q.section_id, q.question_text, q.question_type, q.required, q.weight "
        "FROM Question q JOIN Section s ON s.section_id = q.section_id "
        "WHERE s.template_id = %s AND q.active_status = 'Active' "
        "ORDER BY q.display_order, q.question_id",
        (template_id,),
    )
    options = query_all(
        "SELECT o.option_id, o.question_id, o.option_text, o.option_value, o.score_value "
        "FROM QuestionOption o "
        "JOIN Question q ON q.question_id = o.question_id "
        "JOIN Section s ON s.section_id = q.section_id "
        "WHERE s.template_id = %s "
        "ORDER BY o.display_order, o.option_id",
        (template_id,),
    )

    options_by_question = {}
    for option in options:
        option["score_value"] = _num(option["score_value"])
        options_by_question.setdefault(option.pop("question_id"), []).append(option)

    questions_by_section = {}
    for question in questions:
        question["required"] = bool(question["required"])
        question["weight"] = _num(question["weight"])
        question["options"] = options_by_question.get(question["question_id"], [])
        questions_by_section.setdefault(question.pop("section_id"), []).append(question)

    for section in sections:
        section["weight"] = _num(section["weight"])
        section["questions"] = questions_by_section.get(section["section_id"], [])
    return sections


def scoring_errors(sections, medium_threshold, high_threshold):
    """
    Check a template's weights, option risk values, and tier thresholds.

    Works on the builder payload and on load_structure() output.
    Returns a list of messages; empty means the template can be scored.
    """
    errors = []

    if medium_threshold is None or high_threshold is None:
        errors.append("Set the lowest score for the Medium and High risk tiers.")
    elif not (MIN_SCORE < medium_threshold < high_threshold <= MAX_SCORE):
        errors.append(
            "Risk tiers: Medium must start above 0, High must start above Medium, "
            "and High can't start above 100."
        )

    if not sections:
        errors.append("Add at least one section with weighted questions.")
        return errors

    section_total = 0
    for section_number, section in enumerate(sections, start=1):
        label = f"Section {section_number} ({section['section_name']})"
        section_weight = section.get("weight")

        if section_weight is None:
            errors.append(f"{label}: enter a section weight (0 if it isn't scored).")
            continue
        section_total += section_weight

        question_total = 0
        for question_number, question in enumerate(section["questions"], start=1):
            question_label = f"{label}, question {question_number}"
            question_weight = question.get("weight") or 0

            if section_weight == 0:
                if question_weight:
                    errors.append(
                        f"{question_label}: the section has 0% weight, so its questions can't carry weight."
                    )
                continue

            question_total += question_weight

            if question_weight and question["question_type"] in OPTION_TYPES:
                if any(option.get("score_value") is None for option in question["options"]):
                    errors.append(f"{question_label}: give every answer option a risk value from 0 to 100.")

        if section_weight > 0 and abs(question_total - 100) > TOLERANCE:
            errors.append(
                f"{label}: question weights add up to {_fmt(round(question_total, 2))}%, not 100%."
            )

    if abs(section_total - 100) > TOLERANCE:
        errors.append(f"Section weights add up to {_fmt(round(section_total, 2))}%, not 100%.")

    return errors


def template_scoring_errors(template_id):
    """scoring_errors() for a saved template, or ['Template not found']."""
    template = query_one(
        "SELECT medium_threshold, high_threshold FROM QuestionnaireTemplate WHERE template_id = %s",
        (template_id,),
    )
    if not template:
        return ["Template not found."]
    return scoring_errors(
        load_structure(template_id),
        _num(template["medium_threshold"]),
        _num(template["high_threshold"]),
    )


# =========================================================
# SCORING A QUESTIONNAIRE
# =========================================================

def breakdown(instance_id):
    """
    Work out how a questionnaire scores under its template's rules.

    Returns a dict:
        ready       False if the template's scoring isn't set up
        errors      why it isn't ready
        medium_threshold, high_threshold
        rows        one per weighted question: section_name, question_text,
                    question_id, weight (% of total), answer, score, source
                    (score is None for a text answer the reviewer hasn't scored)
    """
    template = query_one(
        "SELECT qt.template_id, qt.medium_threshold, qt.high_threshold "
        "FROM QuestionnaireInstance qi "
        "JOIN QuestionnaireTemplate qt ON qt.template_id = qi.template_id "
        "WHERE qi.instance_id = %s",
        (instance_id,),
    )
    if not template:
        raise ScoreError("Questionnaire not found.")

    medium = _num(template["medium_threshold"])
    high = _num(template["high_threshold"])
    sections = load_structure(template["template_id"])
    result = {
        "medium_threshold": medium,
        "high_threshold": high,
        "errors": scoring_errors(sections, medium, high),
        "rows": [],
    }
    result["ready"] = not result["errors"]
    if not result["ready"]:
        return result

    responses = {
        row["question_id"]: row
        for row in query_all(
            "SELECT question_id, response_value, selected_option_id "
            "FROM Response WHERE instance_id = %s",
            (instance_id,),
        )
    }
    saved_scores = {
        row["question_id"]: _num(row["score"])
        for row in query_all(
            "SELECT question_id, score FROM QuestionScore WHERE instance_id = %s",
            (instance_id,),
        )
    }

    for section in sections:
        if not section["weight"]:
            continue
        for question in section["questions"]:
            if not question["weight"]:
                continue

            response = responses.get(question["question_id"]) or {}
            row = {
                "question_id": question["question_id"],
                "section_name": section["section_name"],
                "question_text": question["question_text"],
                "weight": round(section["weight"] * question["weight"] / 100, 2),
                "answer": None,
                "score": MAX_SCORE,
                "source": SOURCE_UNANSWERED,
            }

            if question["question_type"] in OPTION_TYPES:
                chosen = next(
                    (option for option in question["options"]
                     if option["option_id"] == response.get("selected_option_id")),
                    None,
                )
                if chosen:
                    row.update(answer=chosen["option_text"], score=chosen["score_value"], source=SOURCE_OPTION)
            else:
                text = (response.get("response_value") or "").strip()
                if text:
                    row.update(
                        answer=text,
                        score=saved_scores.get(question["question_id"]),
                        source=SOURCE_REVIEWER,
                    )

            result["rows"].append(row)

    return result


def total_score(rows):
    """Weighted total, rounded to 2 decimals. Every row must have a score."""
    return round(sum(row["weight"] * row["score"] / 100 for row in rows), 2)


def latest_result(instance_id):
    """Return the latest assessment and risk score, or None."""
    return query_one(
        """
        SELECT
            a.assessment_id,
            a.overall_notes,
            a.assessment_date,
            rs.score,
            rs.risk_tier,
            rs.rationale,
            u.name AS reviewer_name
        FROM Assessment a
        LEFT JOIN RiskScore rs
            ON rs.assessment_id = a.assessment_id
        LEFT JOIN User u
            ON u.user_id = a.reviewer_id
        WHERE a.instance_id = %s
        ORDER BY
            a.assessment_date DESC,
            a.assessment_id DESC,
            rs.risk_score_id DESC
        LIMIT 1
        """,
        (instance_id,),
    )


def save_assessment(
    instance_id,
    status,
    reviewer_id,
    reviewer_scores,
    notes,
):
    """
    Calculate the weighted score, record it, and move the questionnaire to Assessed.

    reviewer_scores maps question_id -> the reviewer's raw 0-100 input for
    each answered text question. Every one of them is required.

    Each save adds a RiskScore row, so earlier scores are kept as
    history. The dashboard shows the latest one.

    Returns (score, tier).
    """

    normalized_status = workflow.normalize(status)

    if normalized_status not in SCORABLE_STATUSES:
        raise ScoreError(
            "A risk score can only be recorded after the "
            "questionnaire has been approved."
        )

    result = breakdown(instance_id)

    if not result["ready"]:
        raise ScoreError(
            "This questionnaire's template doesn't have risk scoring set up, "
            "so it can't be scored. " + result["errors"][0]
        )

    # Validate every reviewer score before writing anything
    entered = {}
    for row in result["rows"]:
        if row["source"] == SOURCE_REVIEWER:
            row["score"] = parse_score(
                reviewer_scores.get(row["question_id"]),
                f"“{row['question_text']}”",
            )
            entered[row["question_id"]] = row["score"]

    score = total_score(result["rows"])
    medium = result["medium_threshold"]
    high = result["high_threshold"]
    tier = tier_for(score, medium, high)

    assessment = query_one(
        """
        SELECT assessment_id
        FROM Assessment
        WHERE instance_id = %s
        ORDER BY assessment_date DESC, assessment_id DESC
        LIMIT 1
        """,
        (instance_id,),
    )

    if assessment:

        assessment_id = assessment["assessment_id"]

        execute(
            """
            UPDATE Assessment
            SET
                reviewer_id = %s,
                overall_notes = %s,
                assessment_status = 'Completed',
                assessment_date = CURRENT_TIMESTAMP
            WHERE assessment_id = %s
            """,
            (
                reviewer_id,
                notes,
                assessment_id,
            ),
        )

    else:

        assessment_id = execute(
            """
            INSERT INTO Assessment
                (
                    instance_id,
                    reviewer_id,
                    assessment_status,
                    overall_notes
                )
            VALUES (%s, %s, 'Completed', %s)
            """,
            (
                instance_id,
                reviewer_id,
                notes,
            ),
        )

    # Keep only the latest reviewer score per text question
    execute("DELETE FROM QuestionScore WHERE instance_id = %s", (instance_id,))
    for question_id, question_score in entered.items():
        execute(
            "INSERT INTO QuestionScore (instance_id, question_id, score, scored_by) "
            "VALUES (%s, %s, %s, %s)",
            (instance_id, question_id, question_score, reviewer_id),
        )

    execute(
        """
        INSERT INTO RiskScore
            (
                assessment_id,
                score,
                risk_tier,
                rationale
            )
        VALUES (%s, %s, %s, %s)
        """,
        (
            assessment_id,
            score,
            tier,
            (
                f"Weighted score from {len(result['rows'])} questions. "
                f"Tiers: Low below {_fmt(medium)}, Medium {_fmt(medium)} to below "
                f"{_fmt(high)}, High {_fmt(high)} and up."
            ),
        ),
    )

    # First assessment:
    # Approved -> Assessed
    #
    # If already Assessed, the score can simply be updated without
    # attempting another workflow transition.
    if normalized_status == workflow.APPROVED:
        workflow.set_status(
            instance_id,
            workflow.ASSESSED,
        )

    return score, tier
