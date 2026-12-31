from datetime import date

from flask import Blueprint, flash, redirect, request, url_for

from app.auth import RISK_REVIEWER, restrict_blueprint
from app.db import execute, query_one


mitigations_bp = Blueprint("mitigations", __name__)
restrict_blueprint(mitigations_bp, RISK_REVIEWER)

VALID_STATUSES = ("Not Started", "In Progress", "Completed")


@mitigations_bp.route("/assessment/<int:assessment_id>/create", methods=["POST"])
def create_mitigation(assessment_id):
    """Create a mitigation action for a specific risk assessment."""

    assessment = query_one(
        """
        SELECT assessment_id, instance_id
        FROM Assessment
        WHERE assessment_id = %s
        """,
        (assessment_id,),
    )

    if not assessment:
        flash("Risk assessment not found.", "danger")
        return redirect(url_for("main.dashboard"))

    action_description = (
        request.form.get("action_description") or ""
    ).strip()

    owner = (
        request.form.get("owner") or ""
    ).strip() or None

    due_date = (
        request.form.get("due_date") or ""
    ).strip() or None

    status = (
        request.form.get("status") or "Not Started"
    ).strip()

    if not action_description:
        flash("Action description is required.", "danger")
        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=assessment["instance_id"],
            ) + "#mitigation-actions"
        )

    if status not in VALID_STATUSES:
        flash("Invalid mitigation status.", "danger")
        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=assessment["instance_id"],
            ) + "#mitigation-actions"
        )

    completion_date = date.today() if status == "Completed" else None

    execute(
        """
        INSERT INTO MitigationAction
            (
                assessment_id,
                action_description,
                owner,
                due_date,
                status,
                completion_date
            )
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            assessment_id,
            action_description,
            owner,
            due_date,
            status,
            completion_date,
        ),
    )

    flash("Mitigation action created successfully.", "success")

    return redirect(
        url_for(
            "reviews.review_questionnaire",
            instance_id=assessment["instance_id"],
        ) + "#mitigation-actions"
    )


@mitigations_bp.route("/<int:mitigation_id>/update", methods=["POST"])
def update_mitigation(mitigation_id):
    """Update an existing mitigation action."""

    mitigation = query_one(
        """
        SELECT
            ma.mitigation_id,
            ma.assessment_id,
            ma.status,
            ma.completion_date,
            a.instance_id
        FROM MitigationAction ma
        JOIN Assessment a
            ON a.assessment_id = ma.assessment_id
        WHERE ma.mitigation_id = %s
        """,
        (mitigation_id,),
    )

    if not mitigation:
        flash("Mitigation action not found.", "danger")
        return redirect(url_for("main.dashboard"))

    action_description = (
        request.form.get("action_description") or ""
    ).strip()

    owner = (
        request.form.get("owner") or ""
    ).strip() or None

    due_date = (
        request.form.get("due_date") or ""
    ).strip() or None

    status = (
        request.form.get("status") or "Not Started"
    ).strip()

    if not action_description:
        flash("Action description is required.", "danger")
        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=mitigation["instance_id"],
            ) + "#mitigation-actions"
        )

    if status not in VALID_STATUSES:
        flash("Invalid mitigation status.", "danger")
        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=mitigation["instance_id"],
            ) + "#mitigation-actions"
        )

    completion_date = None
    if status == "Completed":
        completion_date = (
            mitigation["completion_date"]
            if mitigation["status"] == "Completed" and mitigation["completion_date"]
            else date.today()
        )

    execute(
        """
        UPDATE MitigationAction
        SET
            action_description = %s,
            owner = %s,
            due_date = %s,
            status = %s,
            completion_date = %s
        WHERE mitigation_id = %s
        """,
        (
            action_description,
            owner,
            due_date,
            status,
            completion_date,
            mitigation_id,
        ),
    )

    flash("Mitigation action updated successfully.", "success")

    return redirect(
        url_for(
            "reviews.review_questionnaire",
            instance_id=mitigation["instance_id"],
        ) + "#mitigation-actions"
    )