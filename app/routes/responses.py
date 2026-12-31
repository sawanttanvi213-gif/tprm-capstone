from flask import Blueprint, abort, render_template, jsonify, request, redirect, url_for
from flask_login import current_user

from app.auth import RISK_MANAGER, RISK_SUBMITTER, restrict_blueprint
from app.db import execute, query_one, query_all
from app.workflow import (
    IN_PROGRESS,
    SUBMITTED,
    can_respond,
    set_status,
)


responses_bp = Blueprint("responses", __name__)

# Risk Managers may view submitted responses; only the assigned submitter edits.
restrict_blueprint(responses_bp, RISK_SUBMITTER, RISK_MANAGER)


@responses_bp.route("/<int:instance_id>", methods=["GET", "POST"])
def respond(instance_id):
    """
    Allow a Risk Submitter to view, save, submit, correct, and resubmit
    an assigned questionnaire.

    Issue #55:
    Returned questionnaires become editable again and the submitter can
    see the latest reviewer send-back feedback.
    """

    # ---------------------------------------------------------
    # Questionnaire assignment
    # ---------------------------------------------------------

    instance = query_one(
        """
        SELECT
            qi.instance_id,
            qi.template_id,
            qi.status,
            qi.due_date,
            qi.submission_date,
            qi.assigned_to,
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
        return jsonify(error="Questionnaire assignment not found"), 404

    # ---------------------------------------------------------
    # Authorization
    # ---------------------------------------------------------

    is_submitter = current_user.has_role(RISK_SUBMITTER)

    # Submitters may only access questionnaires assigned to them.
    if is_submitter and instance["assigned_to"] != current_user.id:
        abort(403)

    # Only the assigned submitter may POST questionnaire responses.
    if request.method == "POST" and not is_submitter:
        abort(403)

    # ---------------------------------------------------------
    # Questionnaire sections
    # ---------------------------------------------------------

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

    # ---------------------------------------------------------
    # Questions and options
    # ---------------------------------------------------------

    for section in sections:

        questions = query_all(
            """
            SELECT
                question_id,
                question_text,
                question_type,
                display_order,
                required
            FROM Question
            WHERE section_id = %s
              AND active_status = 'Active'
            ORDER BY display_order, question_id
            """,
            (section["section_id"],),
        )

        for question in questions:

            options = query_all(
                """
                SELECT
                    option_id,
                    option_text,
                    option_value,
                    display_order
                FROM QuestionOption
                WHERE question_id = %s
                ORDER BY display_order, option_id
                """,
                (question["question_id"],),
            )

            question["options"] = options

        section["questions"] = questions

    error_message = None

    # ---------------------------------------------------------
    # Save Draft / Submit / Resubmit
    # ---------------------------------------------------------

    if request.method == "POST":

        # Assigned, In Progress, and Returned questionnaires are editable.
        if not can_respond(instance["status"]):

            return redirect(
                url_for(
                    "responses.respond",
                    instance_id=instance_id,
                )
            )

        action = request.form.get("action", "save")

        # -----------------------------------------------------
        # Validate required questions on submit/resubmit
        # -----------------------------------------------------

        if action == "submit":

            missing_questions = []

            for section in sections:

                for question in section["questions"]:

                    if question["required"]:

                        field_name = (
                            f"question_{question['question_id']}"
                        )

                        answer = request.form.get(field_name)

                        if answer is None or not str(answer).strip():

                            missing_questions.append(
                                question["question_text"]
                            )

            if missing_questions:

                error_message = (
                    "Please answer all required questions "
                    "before submitting."
                )

        # Validate every supplied choice before writing any answers or status.
        # A nonempty value alone does not make a required choice valid.
        for section in sections:
            for question in section["questions"]:
                answer = request.form.get(f"question_{question['question_id']}")
                if question["question_type"] in ("radio", "select") and answer and answer.strip():
                    valid_ids = {str(option["option_id"]) for option in question["options"]}
                    if answer not in valid_ids:
                        error_message = "Please select a valid option for each choice question."

        # Save answers if validation passed OR user clicked Save Draft
        # -----------------------------------------------------
        # Save responses
        # -----------------------------------------------------

        if not error_message:

            for section in sections:

                for question in section["questions"]:

                    question_id = question["question_id"]

                    field_name = f"question_{question_id}"

                    answer = request.form.get(field_name)

                    # Clearing an answer must also clear its persisted draft.
                    # Skip unanswered fields.
                    if answer is None or not str(answer).strip():
                        execute(
                            "DELETE FROM Response WHERE instance_id = %s AND question_id = %s",
                            (instance_id, question_id),
                        )
                        continue

                    existing = query_one(
                        """
                        SELECT response_id
                        FROM Response
                        WHERE instance_id = %s
                          AND question_id = %s
                        """,
                        (
                            instance_id,
                            question_id,
                        ),
                    )

                    # -----------------------------------------
                    # Option-based questions
                    # -----------------------------------------

                    if question["question_type"] in (
                        "radio",
                        "select",
                    ):

                        # All choices were checked against this question above.
                        selected_option_id = int(answer)
                        try:
                            selected_option_id = int(answer)

                        except (TypeError, ValueError):
                            continue

                        # Confirm that the selected option belongs
                        # to this question.
                        valid_option = query_one(
                            """
                            SELECT option_id
                            FROM QuestionOption
                            WHERE option_id = %s
                              AND question_id = %s
                            """,
                            (
                                selected_option_id,
                                question_id,
                            ),
                        )

                        if not valid_option:
                            continue

                        response_value = None

                    # -----------------------------------------
                    # Text-based questions
                    # -----------------------------------------

                    else:

                        selected_option_id = None
                        response_value = str(answer).strip()

                    # -----------------------------------------
                    # Update existing response
                    # -----------------------------------------

                    if existing:

                        execute(
                            """
                            UPDATE Response
                            SET
                                response_value = %s,
                                selected_option_id = %s,
                                submitted_by = %s,
                                last_updated = CURRENT_TIMESTAMP
                            WHERE response_id = %s
                            """,
                            (
                                response_value,
                                selected_option_id,
                                current_user.id,
                                existing["response_id"],
                            ),
                        )

                    # -----------------------------------------
                    # Insert new response
                    # -----------------------------------------

                    else:

                        execute(
                            """
                            INSERT INTO Response
                                (
                                    instance_id,
                                    question_id,
                                    response_value,
                                    selected_option_id,
                                    submitted_by
                                )
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (
                                instance_id,
                                question_id,
                                response_value,
                                selected_option_id,
                                current_user.id,
                            ),
                        )

            # -------------------------------------------------
            # Submit / Resubmit
            # -------------------------------------------------

            if action == "submit":

                # Shared workflow handles:
                #
                # Assigned -> Submitted
                # In Progress -> Submitted
                # Returned -> Submitted
                set_status(
                    instance_id,
                    SUBMITTED,
                )

                # Update the submission date on both initial
                # submission and resubmission.
                execute(
                    """
                    UPDATE QuestionnaireInstance
                    SET submission_date = CURRENT_TIMESTAMP
                    WHERE instance_id = %s
                    """,
                    (instance_id,),
                )

                return redirect(
                    url_for(
                        "responses.respond",
                        instance_id=instance_id,
                        submitted="1",
                    )
                )

            # -------------------------------------------------
            # Save Draft
            # -------------------------------------------------

            else:

                # When correcting a Returned questionnaire,
                # keep the status Returned until the submitter
                # explicitly resubmits.
                if instance["status"] != "Returned":

                    set_status(
                        instance_id,
                        IN_PROGRESS,
                    )

                return redirect(
                    url_for(
                        "responses.respond",
                        instance_id=instance_id,
                        saved="1",
                    )
                )

    # ---------------------------------------------------------
    # Load previously saved responses
    # ---------------------------------------------------------

    saved_responses = query_all(
        """
        SELECT
            question_id,
            response_value,
            selected_option_id
        FROM Response
        WHERE instance_id = %s
        """,
        (instance_id,),
    )

    responses = {
        response["question_id"]: response
        for response in saved_responses
    }

    # ---------------------------------------------------------
    # Preserve form values after validation error
    # ---------------------------------------------------------

    if request.method == "POST" and error_message:

        for section in sections:

            for question in section["questions"]:

                question_id = question["question_id"]

                field_name = f"question_{question_id}"

                answer = request.form.get(field_name)

                if answer is None:
                    continue

                if question["question_type"] in (
                    "radio",
                    "select",
                ):

                    try:
                        selected_option_id = int(answer)

                    except (TypeError, ValueError):
                        selected_option_id = None

                    responses[question_id] = {
                        "question_id": question_id,
                        "response_value": None,
                        "selected_option_id": selected_option_id,
                    }

                else:

                    responses[question_id] = {
                        "question_id": question_id,
                        "response_value": answer,
                        "selected_option_id": None,
                    }

    # ---------------------------------------------------------
    # Issue #55 - Latest send-back feedback
    # ---------------------------------------------------------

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
          AND r.review_status = 'Returned'
          AND c.question_id IS NULL
        ORDER BY
            c.created_date DESC,
            c.comment_id DESC
        LIMIT 1
        """,
        (instance_id,),
    )

    # ---------------------------------------------------------
    # Render
    # ---------------------------------------------------------

    return render_template(
        "responses/respond.html",
        instance=instance,
        sections=sections,
        responses=responses,
        error_message=error_message,
        saved=request.args.get("saved"),
        submitted=request.args.get("submitted"),

        # Issue #55
        send_back_feedback=send_back_feedback,

        editable=(
            is_submitter
            and can_respond(instance["status"])
        ),
    )