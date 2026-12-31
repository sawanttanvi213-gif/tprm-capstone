from datetime import date

from flask import Blueprint, jsonify, render_template, request

from app import risk
from app.auth import RISK_MANAGER, RISK_SUBMITTER, restrict_blueprint
from app.db import execute, query_all, query_one

assignments_bp = Blueprint("assignments", __name__)
restrict_blueprint(assignments_bp, RISK_MANAGER)

# Status given to a new questionnaire instance when it is assigned.
# (Later stages - In Progress, Submitted, Under Review, Completed -
#  are set by the response and review features.)
ASSIGNED_STATUS = "Assigned"


# --- Questionnaire Assignments page ---
@assignments_bp.route("/")
def list_assignments():
    return render_template("assignments/list.html")


# --- Dropdown options for the assignment form ---
@assignments_bp.route("/api/options", methods=["GET"])
def get_options():
    # Only templates whose risk scoring is set up can be assigned
    templates = [
        template
        for template in query_all(
            "SELECT template_id, template_name, version "
            "FROM QuestionnaireTemplate ORDER BY template_name"
        )
        if not risk.template_scoring_errors(template["template_id"])
    ]
    third_parties = query_all(
        "SELECT third_party_id, name "
        "FROM ThirdParty WHERE status = 'Active' ORDER BY name"
    )
    submitters = query_all(
        "SELECT user_id, name, email "
        "FROM User WHERE role = %s AND status = 'Active' ORDER BY name",
        (RISK_SUBMITTER,),
    )
    return jsonify(templates=templates, third_parties=third_parties, submitters=submitters)


# --- Read questionnaire instances (R in CRUD) ---
@assignments_bp.route("/api", methods=["GET"])
def get_assignments():
    rows = query_all(
        "SELECT qi.instance_id, qi.status, "
        "       DATE_FORMAT(qi.assigned_date, '%%Y-%%m-%%d') AS assigned_date, "
        "       DATE_FORMAT(qi.due_date, '%%Y-%%m-%%d') AS due_date, "
        "       qt.template_name, qt.version, "
        "       tp.name AS third_party_name, "
        "       u.name AS assigned_to_name "
        "FROM QuestionnaireInstance qi "
        "JOIN QuestionnaireTemplate qt ON qt.template_id = qi.template_id "
        "JOIN ThirdParty tp ON tp.third_party_id = qi.third_party_id "
        "LEFT JOIN User u ON u.user_id = qi.assigned_to "
        "ORDER BY qi.assigned_date DESC, qi.instance_id DESC"
    )
    return jsonify(rows)


# --- Create an instance from a template and assign it (C in CRUD) ---
@assignments_bp.route("/api", methods=["POST"])
def create_assignment():
    if not request.is_json:
        return jsonify(error="Invalid submission"), 400

    data = request.get_json()

    template_id = _to_int(data.get("template_id"))
    third_party_id = _to_int(data.get("third_party_id"))
    assigned_to = _to_int(data.get("assigned_to"))  # optional
    due_date_text = (data.get("due_date") or "").strip()  # optional, YYYY-MM-DD

    if not template_id:
        return jsonify(error="Please select a questionnaire template"), 400
    if not third_party_id:
        return jsonify(error="Please select a third party"), 400

    if not query_one(
        "SELECT template_id FROM QuestionnaireTemplate WHERE template_id = %s", (template_id,)
    ):
        return jsonify(error="Selected template does not exist"), 400
    scoring_errors = risk.template_scoring_errors(template_id)
    if scoring_errors:
        return jsonify(
            error="This template's risk scoring isn't set up, so it can't be assigned. "
            "Open it in the Questionnaire Builder (or create a new version) to fix it: "
            + scoring_errors[0]
        ), 400
    if not query_one(
        "SELECT third_party_id FROM ThirdParty WHERE third_party_id = %s", (third_party_id,)
    ):
        return jsonify(error="Selected third party does not exist"), 400
    if assigned_to and not query_one(
        "SELECT user_id FROM User WHERE user_id = %s AND role = %s",
        (assigned_to, RISK_SUBMITTER),
    ):
        return jsonify(error="Selected submitter does not exist"), 400

    due_date = None
    if due_date_text:
        try:
            due_date = date.fromisoformat(due_date_text)
        except ValueError:
            return jsonify(error="Due date is not a valid date"), 400
        if due_date < date.today():
            return jsonify(error="Due date cannot be in the past"), 400

    new_id = execute(
        "INSERT INTO QuestionnaireInstance "
        "(template_id, third_party_id, assigned_to, due_date, status) "
        "VALUES (%s, %s, %s, %s, %s)",
        (template_id, third_party_id, assigned_to, due_date, ASSIGNED_STATUS),
    )
    return jsonify(message="Questionnaire assigned", instance_id=new_id), 201


# --- Cancel an assignment (D in CRUD) ---
# Only allowed before the submitter has started, so no answers are lost.
@assignments_bp.route("/api/<int:instance_id>", methods=["DELETE"])
def delete_assignment(instance_id):
    row = query_one(
        "SELECT status FROM QuestionnaireInstance WHERE instance_id = %s", (instance_id,)
    )
    if not row:
        return jsonify(error="Assignment not found"), 404
    if row["status"] not in (ASSIGNED_STATUS, "Draft"):
        return jsonify(error="Only assignments that have not been started can be cancelled"), 400

    execute("DELETE FROM QuestionnaireInstance WHERE instance_id = %s", (instance_id,))
    return jsonify(message="Assignment cancelled")


def _to_int(value):
    """Turn a form value into an int, or None if it is blank/invalid."""
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
