"""
Questionnaire workflow (Issue #5 + Issue #55).

This module defines the questionnaire lifecycle so every feature
uses the same status names and transition rules.

Normal path:
    Assigned -> In Progress -> Submitted -> Under Review
             -> Approved -> Assessed -> Completed

Correction path:
    Under Review -> Returned -> Submitted -> Under Review
"""

from app.db import execute, query_one


# =========================================================
# WORKFLOW STATUSES
# =========================================================

ASSIGNED = "Assigned"
IN_PROGRESS = "In Progress"
SUBMITTED = "Submitted"
UNDER_REVIEW = "Under Review"
RETURNED = "Returned"
APPROVED = "Approved"
ASSESSED = "Assessed"
COMPLETED = "Completed"


STATUSES = [
    ASSIGNED,
    IN_PROGRESS,
    SUBMITTED,
    UNDER_REVIEW,
    RETURNED,
    APPROVED,
    ASSESSED,
    COMPLETED,
]


# =========================================================
# ALLOWED TRANSITIONS
# =========================================================

TRANSITIONS = {
    ASSIGNED: {
        IN_PROGRESS,
        SUBMITTED,
    },

    IN_PROGRESS: {
        IN_PROGRESS,
        SUBMITTED,
    },

    SUBMITTED: {
        UNDER_REVIEW,
    },

    # Issue #55:
    # Reviewer can return or approve the submission.
    UNDER_REVIEW: {
        RETURNED,
        APPROVED,
    },

    # Returned questionnaires may remain Returned while
    # corrections are saved, then move back to Submitted.
    RETURNED: {
        RETURNED,
        SUBMITTED,
    },

    # Assessment is only available after approval.
    APPROVED: {
        ASSESSED,
    },

    ASSESSED: {
        COMPLETED,
    },

    COMPLETED: set(),
}


# =========================================================
# MANUAL WORKFLOW STEPS
# =========================================================

MANUAL_STEPS = {
    ASSESSED: COMPLETED,
}


# Stages visible/relevant to Risk Reviewers.
REVIEW_STAGES = (
    SUBMITTED,
    UNDER_REVIEW,
    RETURNED,
    APPROVED,
    ASSESSED,
    COMPLETED,
)


# Statuses where a Risk Submitter can edit answers.
SUBMITTER_EDITABLE = {
    ASSIGNED,
    IN_PROGRESS,
    RETURNED,
}


# =========================================================
# WORKFLOW ERROR
# =========================================================

class WorkflowError(ValueError):
    """Raised when an invalid workflow transition is attempted."""

    pass


# =========================================================
# HELPERS
# =========================================================

def normalize(status):
    """
    Normalize legacy questionnaire statuses.

    Older database rows may contain Draft, NULL, or an empty
    value. Treat those records as Assigned.
    """

    if status in (None, "", "Draft"):
        return ASSIGNED

    return status


def stage_index(status):
    """
    Return the position of a questionnaire status in STATUSES.

    Returns -1 for an unknown status.
    """

    status = normalize(status)

    if status in STATUSES:
        return STATUSES.index(status)

    return -1


def can_respond(status):
    """
    Return True when the submitter is allowed to edit answers.
    """

    return normalize(status) in SUBMITTER_EDITABLE


def next_manual_step(status):
    """
    Return the next Risk Manager manual workflow step.

    Currently:
        Assessed -> Completed
    """

    return MANUAL_STEPS.get(
        normalize(status)
    )


def can_move(current_status, new_status):
    """
    Return True when a workflow transition is allowed.
    """

    current_status = normalize(
        current_status
    )

    return new_status in TRANSITIONS.get(
        current_status,
        set(),
    )


# =========================================================
# CHANGE QUESTIONNAIRE STATUS
# =========================================================

def set_status(instance_id, new_status):
    """
    Validate and apply a questionnaire workflow transition.

    Issue #55 paths:

        Under Review -> Returned
        Returned -> Submitted
        Submitted -> Under Review
        Under Review -> Approved
        Approved -> Assessed
    """

    if new_status not in STATUSES:

        raise WorkflowError(
            f"Unknown questionnaire status: {new_status}"
        )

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

        raise WorkflowError(
            "Questionnaire instance not found."
        )

    current_status = normalize(
        instance["status"]
    )

    # A no-op is safe. This is useful for Save Draft while a
    # questionnaire is already In Progress or Returned.
    if current_status == new_status:
        return new_status

    if not can_move(
        current_status,
        new_status,
    ):

        raise WorkflowError(
            f"Cannot move questionnaire from "
            f"'{current_status}' to '{new_status}'."
        )

    execute(
        """
        UPDATE QuestionnaireInstance
        SET status = %s
        WHERE instance_id = %s
        """,
        (
            new_status,
            instance_id,
        ),
    )


    # =====================================================
    # ASSESSED
    # =====================================================

    if new_status == ASSESSED:

        # Close ONLY the latest approved review.
        #
        # Do not update historical Returned reviews.
        # We need those records to preserve the send-back
        # history required by Issue #55.

        approved_review = query_one(
            """
            SELECT review_id
            FROM Review
            WHERE instance_id = %s
              AND review_status = 'Approved'
            ORDER BY review_id DESC
            LIMIT 1
            """,
            (instance_id,),
        )

        if approved_review:

            execute(
                """
                UPDATE Review
                SET
                    review_status = 'Completed',
                    review_date = CURRENT_TIMESTAMP
                WHERE review_id = %s
                """,
                (
                    approved_review["review_id"],
                ),
            )


    # =====================================================
    # COMPLETED
    # =====================================================

    if new_status == COMPLETED:

        # Import here to avoid a circular import during
        # application startup.
        from app import reassessment

        reassessment.schedule_after_completion(
            instance_id
        )


    return new_status