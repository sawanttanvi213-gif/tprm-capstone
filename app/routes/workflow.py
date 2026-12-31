from datetime import date, datetime

from flask import Blueprint, jsonify, render_template, request, url_for
from flask_login import current_user

from app import auth, workflow
from app.auth import (
    ADMIN,
    RISK_MANAGER,
    RISK_REVIEWER,
    RISK_SUBMITTER,
    restrict_blueprint,
)
from app.db import query_all, query_one


# =========================================================
# BLUEPRINT
# =========================================================

workflow_bp = Blueprint(
    "workflow",
    __name__,
)

restrict_blueprint(
    workflow_bp,
    RISK_MANAGER,
    RISK_REVIEWER,
    RISK_SUBMITTER,
    ADMIN,
)


# =========================================================
# HELPERS
# =========================================================

def _format_date(value):
    """
    Convert database date/datetime values into JSON-friendly strings.
    """

    if value is None:
        return None

    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")

    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")

    return str(value)


def _is_overdue(due_date, status):
    """
    Return True when an unfinished questionnaire is past its due date.
    """

    if not due_date:
        return False

    if status == workflow.COMPLETED:
        return False

    if isinstance(due_date, datetime):
        due = due_date.date()

    elif isinstance(due_date, date):
        due = due_date

    else:
        try:
            due = datetime.strptime(
                str(due_date)[:10],
                "%Y-%m-%d",
            ).date()

        except (TypeError, ValueError):
            return False

    return due < date.today()


def _can_see_instance(instance):
    """
    Apply role-based visibility to workflow records.
    """

    if current_user.has_role(ADMIN):
        return True

    if current_user.has_role(RISK_MANAGER):
        return True

    if current_user.has_role(RISK_SUBMITTER):
        return instance["assigned_to"] == current_user.id

    if current_user.has_role(RISK_REVIEWER):
        return (
            workflow.normalize(instance["status"])
            in workflow.REVIEW_STAGES
        )

    return False


# =========================================================
# WORKFLOW TRACKER PAGE
# =========================================================

@workflow_bp.route("/", methods=["GET"])
def tracker():
    """
    Render the existing workflow tracking page.

    The page loads questionnaire data from get_workflow()
    using AJAX.
    """

    return render_template(
        "workflow/tracker.html",
        statuses=workflow.STATUSES,
        auth=auth,
    )


# =========================================================
# WORKFLOW JSON API
# =========================================================

@workflow_bp.route("/api", methods=["GET"])
def get_workflow():
    """
    Return questionnaire workflow information for tracker.html.

    Issue #55 workflow:

        Assigned
            -> In Progress
            -> Submitted
            -> Under Review
            -> Approved
            -> Assessed
            -> Completed

    Correction cycle:

        Under Review
            -> Returned
            -> Submitted
            -> Under Review
    """

    rows = query_all(
        """
        SELECT
            qi.instance_id,
            qi.status,
            qi.assigned_date,
            qi.due_date,
            qi.submission_date,
            qi.assigned_to,

            qt.template_name,

            tp.name AS third_party_name,

            submitter.name AS assigned_to_name,

            latest_review.review_date

        FROM QuestionnaireInstance qi

        JOIN QuestionnaireTemplate qt
            ON qt.template_id = qi.template_id

        JOIN ThirdParty tp
            ON tp.third_party_id = qi.third_party_id

        LEFT JOIN User submitter
            ON submitter.user_id = qi.assigned_to

        LEFT JOIN Review latest_review
            ON latest_review.review_id = (
                SELECT r.review_id
                FROM Review r
                WHERE r.instance_id = qi.instance_id
                ORDER BY r.review_id DESC
                LIMIT 1
            )

        ORDER BY qi.instance_id DESC
        """
    )

    items = []

    counts = {
        status: 0
        for status in workflow.STATUSES
    }

    for row in rows:

        status = workflow.normalize(
            row["status"]
        )

        row["status"] = status

        if not _can_see_instance(row):
            continue

        if status in counts:
            counts[status] += 1

        item = {
            "instance_id": row["instance_id"],
            "third_party_name": row["third_party_name"],
            "template_name": row["template_name"],
            "assigned_to_name": row["assigned_to_name"],
            "assigned_to": row["assigned_to"],

            "status": status,

            "stage": workflow.stage_index(status),

            "assigned_date": _format_date(
                row["assigned_date"]
            ),

            "due_date": _format_date(
                row["due_date"]
            ),

            "submission_date": _format_date(
                row["submission_date"]
            ),

            "review_date": _format_date(
                row["review_date"]
            ),

            "overdue": _is_overdue(
                row["due_date"],
                status,
            ),

            "respond_url": url_for(
                "responses.respond",
                instance_id=row["instance_id"],
            ),

            "review_url": url_for(
                "reviews.review_questionnaire",
                instance_id=row["instance_id"],
            ),
        }

        items.append(item)

    return jsonify(
        {
            "statuses": workflow.STATUSES,
            "counts": counts,
            "items": items,
        }
    )


# =========================================================
# UPDATE WORKFLOW STATUS
# =========================================================

@workflow_bp.route(
    "/api/<int:instance_id>/status",
    methods=["POST"],
)
def update_status(instance_id):
    """
    Perform manager-controlled workflow transitions.

    The current manual transition is:

        Assessed -> Completed

    Reviewer approval/send-back transitions are handled on
    the Review page instead.
    """

    if not current_user.has_role(RISK_MANAGER):

        return jsonify(
            {
                "error": (
                    "Only a Risk Manager can manually "
                    "advance this workflow."
                )
            }
        ), 403

    instance = query_one(
        """
        SELECT
            instance_id,
            status
        FROM QuestionnaireInstance
        WHERE instance_id = %s
        """,
        (instance_id,),
    )

    if not instance:

        return jsonify(
            {
                "error": "Questionnaire instance not found."
            }
        ), 404

    data = request.get_json(
        silent=True
    ) or {}

    requested_status = (
        data.get("status") or ""
    ).strip()

    if not requested_status:

        return jsonify(
            {
                "error": "A workflow status is required."
            }
        ), 400

    current_status = workflow.normalize(
        instance["status"]
    )

    expected_status = workflow.next_manual_step(
        current_status
    )

    if requested_status != expected_status:

        return jsonify(
            {
                "error": (
                    f"Cannot manually move questionnaire "
                    f"from {current_status} to "
                    f"{requested_status}."
                )
            }
        ), 400

    try:

        workflow.set_status(
            instance_id,
            requested_status,
        )

    except workflow.WorkflowError as error:

        return jsonify(
            {
                "error": str(error)
            }
        ), 400

    return jsonify(
        {
            "message": (
                f"Questionnaire moved to "
                f"{requested_status}"
            ),
            "status": requested_status,
        }
    )