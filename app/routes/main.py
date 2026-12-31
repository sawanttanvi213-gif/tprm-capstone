from datetime import date

from flask import Blueprint, abort, current_app, make_response, render_template, request
from flask_login import current_user

from app import reassessment, workflow
from app.auth import ADMIN, RISK_MANAGER, RISK_REVIEWER, RISK_SUBMITTER
from app.db import query_all, query_one

main_bp = Blueprint("main", __name__)


# One row per assignment. Pick the latest assessment (date, then ID) and
# stored score (ID) so multiple reviews/scores never duplicate assignments.
DASHBOARD_SQL = """
    SELECT qi.instance_id, qi.status, qi.assigned_to, qi.assigned_date, qi.due_date,
           qi.submission_date, qt.template_name, qt.version,
           tp.name AS third_party_name, u.name AS assigned_to_name,
           a.assessment_id, a.assessment_status, a.assessment_date,
           a.overall_notes, rs.score, rs.risk_tier, rs.rationale,
           (SELECT COUNT(*) FROM Review r
            WHERE r.instance_id = qi.instance_id) AS review_count,
           (SELECT COUNT(*) FROM Review r
            WHERE r.instance_id = qi.instance_id
              AND r.review_status = 'Completed') AS completed_reviews,
           (SELECT MAX(r.review_date) FROM Review r
            WHERE r.instance_id = qi.instance_id) AS review_date
    FROM QuestionnaireInstance qi
    JOIN QuestionnaireTemplate qt ON qt.template_id = qi.template_id
    JOIN ThirdParty tp ON tp.third_party_id = qi.third_party_id
    LEFT JOIN User u ON u.user_id = qi.assigned_to
    LEFT JOIN Assessment a ON a.assessment_id = (
        SELECT latest.assessment_id FROM Assessment latest
        WHERE latest.instance_id = qi.instance_id
        ORDER BY latest.assessment_date DESC, latest.assessment_id DESC LIMIT 1
    )
    LEFT JOIN RiskScore rs ON rs.risk_score_id = (
        SELECT latest.risk_score_id FROM RiskScore latest
        WHERE latest.assessment_id = a.assessment_id
        ORDER BY latest.risk_score_id DESC LIMIT 1
    )
    ORDER BY qi.assigned_date DESC, qi.instance_id DESC
"""


def _visible_to_current_user(row):
    """Submitters see their own assignments; reviewers see review stages."""
    if current_user.has_role(RISK_SUBMITTER):
        return row["assigned_to"] == current_user.id
    if current_user.has_role(RISK_REVIEWER):
        return row["status"] in workflow.REVIEW_STAGES
    return True


def _count(table):
    row = query_one(f"SELECT COUNT(*) AS n FROM {table}")
    return row["n"] if row else 0


@main_bp.route("/")
def dashboard():
    selected_status = request.args.get("status", "").strip()
    stats = None
    db_error = False
    items = []
    is_reviewer = current_user.has_role(RISK_REVIEWER)
    stages = workflow.REVIEW_STAGES if is_reviewer else workflow.STATUSES
    counts = {status: 0 for status in stages}
    risk_counts = {}
    unscored = 0
    reassessments = []

    try:
        rows = []
        today = date.today()
        for row in query_all(DASHBOARD_SQL):
            row["status"] = workflow.normalize(row["status"])
            if not _visible_to_current_user(row):
                continue
            rows.append(row)
            counts[row["status"]] = counts.get(row["status"], 0) + 1
            row["can_review"] = row["status"] in workflow.REVIEW_STAGES
            row["overdue"] = bool(
                row["due_date"] and row["due_date"] < today
                and workflow.can_respond(row["status"])
            )
            # Never infer a tier or score from the workflow stage or answers.
            if row["risk_tier"]:
                tier = row["risk_tier"]
                risk_counts[tier] = risk_counts.get(tier, 0) + 1
            else:
                unscored += 1

        reassessments = query_all(
            "SELECT r.scheduled_date, r.status, tp.name AS third_party_name "
            "FROM Reassessment r "
            "JOIN ThirdParty tp ON tp.third_party_id = r.third_party_id "
            "WHERE r.completed_date IS NULL AND r.scheduled_date IS NOT NULL "
            "AND r.status = 'Scheduled' "
            "ORDER BY r.scheduled_date, r.reassessment_id LIMIT 5"
        )
        # Overdue / Due soon labels for the panel (Issue #58)
        reassessments = [reassessment.describe(row, today) for row in reassessments]
        stats = {
            "third_parties": _count("ThirdParty"),
            "templates": _count("QuestionnaireTemplate"),
            "instances": len(rows),
            "assessments": _count("Assessment"),
        }
        items = rows
    except Exception:
        current_app.logger.exception("Unable to load assessment status dashboard")
        db_error = True
        stats = None
        counts = {status: 0 for status in stages}
        risk_counts = {}
        unscored = 0
        reassessments = []

    if not db_error and selected_status and selected_status not in counts:
        abort(400, description="Unknown workflow status")

    filtered_items = [
        item for item in items
        if not selected_status or item["status"] == selected_status
    ]
    response = make_response(render_template(
        "index.html", stats=stats, db_error=db_error,
        items=filtered_items, counts=counts, selected_status=selected_status,
        risk_counts=risk_counts, unscored=unscored, reassessments=reassessments,
        # What this role sees and can do (docs/user-roles.md)
        is_overview=current_user.has_role(ADMIN, RISK_MANAGER),
        can_assign=current_user.has_role(RISK_MANAGER),
        can_open_questionnaire=current_user.has_role(ADMIN, RISK_MANAGER, RISK_SUBMITTER),
        can_open_review=current_user.has_role(ADMIN, RISK_REVIEWER),
        show_risk=not current_user.has_role(RISK_SUBMITTER),
    ))
    # Returning from a saved response/review must fetch current database state.
    response.headers["Cache-Control"] = "no-store"
    return response
