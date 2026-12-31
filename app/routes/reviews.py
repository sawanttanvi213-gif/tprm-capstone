from flask import Blueprint, flash, render_template, request, redirect, url_for, jsonify
from flask_login import current_user

from app import risk
from app.auth import RISK_REVIEWER, restrict_blueprint
from app.db import execute, query_one, query_all
from app.workflow import (
    APPROVED,
    RETURNED,
    UNDER_REVIEW,
    WorkflowError,
    set_status,
)


reviews_bp = Blueprint("reviews", __name__)
restrict_blueprint(reviews_bp, RISK_REVIEWER)


@reviews_bp.route("/<int:instance_id>", methods=["GET", "POST"])
def review_questionnaire(instance_id):
    """
    Display a submitted questionnaire and allow a reviewer
    to add or update comments for individual questions.
    """

    # Get questionnaire instance information
    instance = query_one(
        """
        SELECT
            qi.instance_id,
            qi.template_id,
            qi.status,
            qi.submission_date,
            qt.template_name,
            qt.description,
            tp.name AS third_party_name
        FROM QuestionnaireInstance qi
        JOIN QuestionnaireTemplate qt
            ON qt.template_id = qi.template_id
        JOIN ThirdParty tp
            ON tp.third_party_id = qi.third_party_id
        WHERE qi.instance_id = %s
        """,
        (instance_id,),
    )

    if not instance:
        return jsonify(error="Questionnaire instance not found"), 404

    # Reviewer comments should only be added after submission.
    # Returned questionnaires may still be viewed so the reviewer
    # can see the feedback and correction cycle.
    if instance["status"] not in (
        "Submitted",
        "Under Review",
        "Returned",
        "Approved",
        "Assessed",
        "Completed",
    ):
        return jsonify(
            error="Questionnaire must be submitted before review"
        ), 400

    # Admin can view the latest review read-only; only a reviewer
    # starts a review or saves comments.
    is_reviewer = current_user.has_role(RISK_REVIEWER)

    # Get the review record for the current reviewer.
    review = query_one(
        """
        SELECT
            review_id,
            reviewer_id,
            review_status,
            review_date
        FROM Review
        WHERE instance_id = %s
          AND (reviewer_id = %s OR %s)
        ORDER BY review_id DESC
        LIMIT 1
        """,
        (instance_id, current_user.id, not is_reviewer),
    )

    # Start a new review when a questionnaire is submitted or resubmitted.
    #
    # If the previous review was Returned, create a fresh Review record for
    # the new review cycle so the prior send-back reason remains preserved.
    if is_reviewer and instance["status"] == "Submitted":

        if not review or review["review_status"] in (
            "Returned",
            "Approved",
            "Completed",
        ):
            review_id = execute(
                """
                INSERT INTO Review
                    (instance_id, reviewer_id, review_status)
                VALUES (%s, %s, %s)
                """,
                (
                    instance_id,
                    current_user.id,
                    "In Progress",
                ),
            )

            review = query_one(
                """
                SELECT
                    review_id,
                    reviewer_id,
                    review_status,
                    review_date
                FROM Review
                WHERE review_id = %s
                """,
                (review_id,),
            )

        # Move Submitted -> Under Review using the shared workflow.
        try:
            set_status(instance_id, UNDER_REVIEW)
            instance["status"] = UNDER_REVIEW
        except WorkflowError as error:
            flash(str(error), "danger")

    # Preserve the original behavior for a submitted questionnaire
    # that does not yet have any review record.
    elif not review and is_reviewer:

        review_id = execute(
            """
            INSERT INTO Review
                (instance_id, reviewer_id, review_status)
            VALUES (%s, %s, %s)
            """,
            (
                instance_id,
                current_user.id,
                "In Progress",
            ),
        )

        review = query_one(
            """
            SELECT
                review_id,
                reviewer_id,
                review_status,
                review_date
            FROM Review
            WHERE review_id = %s
            """,
            (review_id,),
        )

    # Get sections
    sections = query_all(
        """
        SELECT
            section_id,
            section_name,
            description,
            display_order
        FROM Section
        WHERE template_id = %s
        ORDER BY display_order, section_id
        """,
        (instance["template_id"],),
    )

    # Get questions and submitted responses
    for section in sections:

        questions = query_all(
            """
            SELECT
                q.question_id,
                q.question_text,
                q.question_type,
                q.display_order,
                r.response_value,
                r.selected_option_id,
                qo.option_text AS selected_option_text
            FROM Question q
            LEFT JOIN Response r
                ON r.question_id = q.question_id
               AND r.instance_id = %s
            LEFT JOIN QuestionOption qo
                ON qo.option_id = r.selected_option_id
            WHERE q.section_id = %s
              AND q.active_status = 'Active'
            ORDER BY q.display_order, q.question_id
            """,
            (
                instance_id,
                section["section_id"],
            ),
        )

        section["questions"] = questions

    # Save reviewer comments
    if request.method == "POST":

        if not review:
            flash("No active review was found.", "danger")
            return redirect(
                url_for(
                    "reviews.review_questionnaire",
                    instance_id=instance_id,
                )
            )

        for section in sections:
            for question in section["questions"]:

                question_id = question["question_id"]

                comment_text = request.form.get(
                    f"comment_{question_id}",
                    "",
                ).strip()

                existing_comment = query_one(
                    """
                    SELECT comment_id
                    FROM Comment
                    WHERE review_id = %s
                      AND question_id = %s
                      AND created_by = %s
                    ORDER BY comment_id DESC
                    LIMIT 1
                    """,
                    (
                        review["review_id"],
                        question_id,
                        current_user.id,
                    ),
                )

                # Update existing comment
                if existing_comment:

                    if comment_text:
                        execute(
                            """
                            UPDATE Comment
                            SET comment_text = %s
                            WHERE comment_id = %s
                            """,
                            (
                                comment_text,
                                existing_comment["comment_id"],
                            ),
                        )

                    # If reviewer clears the box, remove the comment
                    else:
                        execute(
                            """
                            DELETE FROM Comment
                            WHERE comment_id = %s
                            """,
                            (existing_comment["comment_id"],),
                        )

                # Create new comment
                elif comment_text:

                    execute(
                        """
                        INSERT INTO Comment
                            (
                                review_id,
                                question_id,
                                comment_text,
                                created_by
                            )
                        VALUES (%s, %s, %s, %s)
                        """,
                        (
                            review["review_id"],
                            question_id,
                            comment_text,
                            current_user.id,
                        ),
                    )

        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=instance_id,
                saved="1",
            )
        )

    # Load existing question-specific comments.
    # question_id IS NOT NULL keeps the Issue #55 overall send-back
    # reason separate from the normal question comments.
    comments = review and query_all(
        """
        SELECT
            question_id,
            comment_text,
            created_date
        FROM Comment
        WHERE review_id = %s
          AND created_by = %s
          AND question_id IS NOT NULL
        ORDER BY created_date
        """,
        (
            review["review_id"],
            review["reviewer_id"],
        ),
    )

    comments_by_question = {
        comment["question_id"]: comment
        for comment in comments or []
    }

    # Load the most recent overall send-back reason for this questionnaire.
    send_back_feedback = query_one(
        """
        SELECT
            c.comment_text,
            c.created_date,
            u.name AS reviewer_name
        FROM Comment c
        JOIN Review r
            ON r.review_id = c.review_id
        JOIN User u
            ON u.user_id = c.created_by
        WHERE r.instance_id = %s
          AND c.question_id IS NULL
        ORDER BY c.created_date DESC, c.comment_id DESC
        LIMIT 1
        """,
        (instance_id,),
    )

    reviewer = query_one(
        """
        SELECT user_id, name, email
        FROM User
        WHERE user_id = %s
        """,
        (review["reviewer_id"] if review else None,),
    )

    # Get the latest risk assessment for this questionnaire
    assessment_result = risk.latest_result(instance_id)

    # Load mitigation actions linked to that assessment
    mitigation_actions = []

    if assessment_result and assessment_result["assessment_id"]:
        mitigation_actions = query_all(
            """
            SELECT
                mitigation_id,
                assessment_id,
                action_description,
                owner,
                due_date,
                status,
                completion_date
            FROM MitigationAction
            WHERE assessment_id = %s
            ORDER BY
                CASE status
                    WHEN 'Not Started' THEN 1
                    WHEN 'In Progress' THEN 2
                    WHEN 'Completed' THEN 3
                    ELSE 4
                END,
                due_date,
                mitigation_id
            """,
            (assessment_result["assessment_id"],),
        )

    return render_template(
        "reviews/review.html",
        instance=instance,
        review=review,
        reviewer=reviewer,
        sections=sections,
        comments=comments_by_question,
        saved=request.args.get("saved"),
        read_only=not is_reviewer,
        result=assessment_result,

        # Risk scoring should only happen after reviewer approval,
        # or while updating an already assessed questionnaire.
        can_score=is_reviewer
        and instance["status"] in ("Approved", "Assessed"),

        # How the answers score under the template's weights (Issue #7)
        scoring=risk.breakdown(instance_id),
        mitigation_actions=mitigation_actions,

        # Issue #55
        send_back_feedback=send_back_feedback,
        can_decide=is_reviewer and instance["status"] == UNDER_REVIEW,
    )


# ---------------------------------------------------------
# Issue #55 - Approval and Review Workflow
# ---------------------------------------------------------

@reviews_bp.route("/<int:instance_id>/decision", methods=["POST"])
def review_decision(instance_id):
    """
    Allow a Risk Reviewer to either return a questionnaire
    for corrections or approve the submission.
    """

    instance = query_one(
        """
        SELECT instance_id, status
        FROM QuestionnaireInstance
        WHERE instance_id = %s
        """,
        (instance_id,),
    )

    if not instance:
        return jsonify(error="Questionnaire instance not found"), 404

    # Decisions are only valid while actively Under Review.
    if instance["status"] != UNDER_REVIEW:
        flash(
            "This questionnaire is not currently awaiting a review decision.",
            "danger",
        )

        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=instance_id,
            )
        )

    review = query_one(
        """
        SELECT
            review_id,
            reviewer_id,
            review_status
        FROM Review
        WHERE instance_id = %s
          AND reviewer_id = %s
        ORDER BY review_id DESC
        LIMIT 1
        """,
        (
            instance_id,
            current_user.id,
        ),
    )

    if not review:
        flash("No active review was found.", "danger")

        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=instance_id,
            )
        )

    decision = (request.form.get("decision") or "").strip()
    reason = (request.form.get("decision_reason") or "").strip()

    # ---------------------------------------------------------
    # SEND BACK FOR CORRECTIONS
    # ---------------------------------------------------------
    if decision == "send_back":

        # A reason is required so the submitter knows what to correct.
        if not reason:
            flash(
                "Please provide a reason before sending the questionnaire back.",
                "danger",
            )

            return redirect(
                url_for(
                    "reviews.review_questionnaire",
                    instance_id=instance_id,
                ) + "#review-decision"
            )

        # Store the overall reason as a review-level comment.
        # question_id = NULL distinguishes it from question comments.
        execute(
            """
            INSERT INTO Comment
                (
                    review_id,
                    question_id,
                    comment_text,
                    created_by
                )
            VALUES (%s, NULL, %s, %s)
            """,
            (
                review["review_id"],
                reason,
                current_user.id,
            ),
        )

        try:
            set_status(instance_id, RETURNED)

        except WorkflowError as error:
            flash(str(error), "danger")

            return redirect(
                url_for(
                    "reviews.review_questionnaire",
                    instance_id=instance_id,
                )
            )

        execute(
            """
            UPDATE Review
            SET
                review_status = 'Returned',
                review_date = CURRENT_TIMESTAMP
            WHERE review_id = %s
            """,
            (review["review_id"],),
        )

        flash(
            "Questionnaire sent back to the submitter for corrections.",
            "success",
        )

        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=instance_id,
            )
        )

    # ---------------------------------------------------------
    # APPROVE SUBMISSION
    # ---------------------------------------------------------
    if decision == "approve":

        try:
            set_status(instance_id, APPROVED)

        except WorkflowError as error:
            flash(str(error), "danger")

            return redirect(
                url_for(
                    "reviews.review_questionnaire",
                    instance_id=instance_id,
                )
            )

        execute(
            """
            UPDATE Review
            SET
                review_status = 'Approved',
                review_date = CURRENT_TIMESTAMP
            WHERE review_id = %s
            """,
            (review["review_id"],),
        )

        flash(
            "Questionnaire approved successfully.",
            "success",
        )

        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=instance_id,
            )
        )

    flash(
        "Please select a valid review decision.",
        "danger",
    )

    return redirect(
        url_for(
            "reviews.review_questionnaire",
            instance_id=instance_id,
        )
    )


# ---------------------------------------------------------
# Weighted risk score (Issue #7): see app/risk.py
# ---------------------------------------------------------

@reviews_bp.route("/<int:instance_id>/assessment", methods=["POST"])
def save_assessment(instance_id):

    instance = query_one(
        """
        SELECT status
        FROM QuestionnaireInstance
        WHERE instance_id = %s
        """,
        (instance_id,),
    )

    if not instance:
        return jsonify(error="Questionnaire instance not found"), 404

    # Issue #55:
    # A questionnaire must be approved before its first risk assessment.
    if instance["status"] not in ("Approved", "Assessed"):
        flash(
            "Approve the questionnaire before completing the risk assessment.",
            "danger",
        )

        return redirect(
            url_for(
                "reviews.review_questionnaire",
                instance_id=instance_id,
            ) + "#review-decision"
        )

    notes = (
        request.form.get("overall_notes") or ""
    ).strip() or None

    # The reviewer's 0-100 scores for text answers, posted as score_<question_id>
    reviewer_scores = {
        int(key.split("_", 1)[1]): value
        for key, value in request.form.items()
        if key.startswith("score_") and key.split("_", 1)[1].isdigit()
    }

    try:
        score, tier = risk.save_assessment(
            instance_id,
            instance["status"],
            current_user.id,
            reviewer_scores,
            notes,
        )

    except risk.ScoreError as error:
        flash(str(error), "danger")

    else:
        flash(
            f"Risk score saved: {score:g} ({tier}). "
            "The questionnaire is now Assessed.",
            "success",
        )

    return redirect(
        url_for(
            "reviews.review_questionnaire",
            instance_id=instance_id,
        ) + "#risk-assessment"
    )