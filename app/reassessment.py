"""
Reassessment scheduling, reminders, and alerts (Issue #58).

When a questionnaire is marked Completed, its third party is scheduled
for reassessment based on the latest risk tier:

    PLACEHOLDER intervals (not yet agreed with the client):
        High   -> every 6 months
        Medium -> every 12 months
        Low    -> every 24 months

Completing a new questionnaire for the same third party counts as doing
the reassessment: any open schedule is closed and a new one is set.

Alerts (shown on the Dashboard, the Reassessments page and in the navbar):
        Overdue   - scheduled date has passed
        Due soon  - due within DUE_SOON_DAYS
        Scheduled - further out

Replace INTERVAL_MONTHS once the client confirms the real frequencies.
Dates are worked out in Python so the SQL runs on MySQL and in the tests.
"""
import calendar
from datetime import date

from app.db import execute, query_all, query_one

# PLACEHOLDER: months until the next reassessment, by risk tier
INTERVAL_MONTHS = {"High": 6, "Medium": 12, "Low": 24}

# Reminders start this many days before the scheduled date
DUE_SOON_DAYS = 30

SCHEDULED = "Scheduled"
COMPLETED = "Completed"
CANCELLED = "Cancelled"

OVERDUE = "Overdue"
DUE_SOON = "Due soon"


class ReassessmentError(ValueError):
    """Raised when a reassessment change is not allowed."""


def add_months(start, months):
    """Same day N months later, clamped to the month's last day (Jan 31 + 1 -> Feb 28)."""
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def next_date_for_tier(tier, today=None):
    """Next reassessment date for a risk tier, or None if the tier is unknown."""
    months = INTERVAL_MONTHS.get(tier)
    return add_months(today or date.today(), months) if months else None


def alert_level(scheduled_date, today=None):
    """Overdue, Due soon, or Scheduled for an open reassessment."""
    days = (scheduled_date - (today or date.today())).days
    if days < 0:
        return OVERDUE
    if days <= DUE_SOON_DAYS:
        return DUE_SOON
    return SCHEDULED


def describe(row, today=None):
    """Add alert fields (level, days_until, message) to a reassessment row."""
    today = today or date.today()
    scheduled = row["scheduled_date"]
    if isinstance(scheduled, str):  # some drivers return dates as text
        scheduled = row["scheduled_date"] = date.fromisoformat(scheduled[:10])
    days = (scheduled - today).days
    row["days_until"] = days
    row["level"] = alert_level(scheduled, today)
    if days < 0:
        row["message"] = f"Overdue by {-days} day{'s' if days != -1 else ''}"
    elif days == 0:
        row["message"] = "Due today"
    else:
        row["message"] = f"Due in {days} day{'s' if days != 1 else ''}"
    return row


OPEN_SQL = (
    "SELECT r.reassessment_id, r.third_party_id, r.previous_assessment_id, "
    "       r.scheduled_date, r.status, tp.name AS third_party_name, "
    "       (SELECT rs.risk_tier FROM RiskScore rs "
    "         WHERE rs.assessment_id = r.previous_assessment_id "
    "         ORDER BY rs.risk_score_id DESC LIMIT 1) AS risk_tier "
    "FROM Reassessment r "
    "JOIN ThirdParty tp ON tp.third_party_id = r.third_party_id "
    "WHERE r.status = 'Scheduled' AND r.completed_date IS NULL "
    "  AND r.scheduled_date IS NOT NULL "
    "ORDER BY r.scheduled_date, r.reassessment_id"
)


def open_reassessments(today=None):
    """Every open reassessment, earliest first, with alert fields."""
    return [describe(row, today) for row in query_all(OPEN_SQL)]


def alert_counts(today=None):
    """How many open reassessments are overdue and due soon."""
    counts = {OVERDUE: 0, DUE_SOON: 0}
    for row in open_reassessments(today):
        if row["level"] in counts:
            counts[row["level"]] += 1
    return counts


def schedule_after_completion(instance_id, today=None):
    """
    Called when a questionnaire moves to Completed.
    Closes the third party's open reassessment (this assessment fulfils it)
    and schedules the next one from the latest risk tier.
    Returns the new scheduled date, or None if there is no risk tier to go on.
    """
    today = today or date.today()
    row = query_one(
        "SELECT qi.third_party_id, a.assessment_id, "
        "       (SELECT rs.risk_tier FROM RiskScore rs "
        "         WHERE rs.assessment_id = a.assessment_id "
        "         ORDER BY rs.risk_score_id DESC LIMIT 1) AS risk_tier "
        "FROM QuestionnaireInstance qi "
        "LEFT JOIN Assessment a ON a.assessment_id = ("
        "    SELECT latest.assessment_id FROM Assessment latest "
        "    WHERE latest.instance_id = qi.instance_id "
        "    ORDER BY latest.assessment_date DESC, latest.assessment_id DESC LIMIT 1) "
        "WHERE qi.instance_id = %s",
        (instance_id,),
    )
    if not row:
        return None

    execute(
        "UPDATE Reassessment SET status = %s, completed_date = %s "
        "WHERE third_party_id = %s AND status = %s AND completed_date IS NULL",
        (COMPLETED, today, row["third_party_id"], SCHEDULED),
    )

    next_date = next_date_for_tier(row["risk_tier"], today)
    if next_date is None:
        return None

    execute(
        "INSERT INTO Reassessment (third_party_id, previous_assessment_id, scheduled_date, status) "
        "VALUES (%s, %s, %s, %s)",
        (row["third_party_id"], row["assessment_id"], next_date, SCHEDULED),
    )
    return next_date


def _open_row(reassessment_id):
    row = query_one(
        "SELECT reassessment_id, status, completed_date FROM Reassessment "
        "WHERE reassessment_id = %s",
        (reassessment_id,),
    )
    if not row:
        raise ReassessmentError("Reassessment not found")
    if row["status"] != SCHEDULED or row["completed_date"]:
        raise ReassessmentError("Only scheduled reassessments can be changed")
    return row


def reschedule(reassessment_id, new_date):
    """Move an open reassessment to a new date."""
    _open_row(reassessment_id)
    execute(
        "UPDATE Reassessment SET scheduled_date = %s WHERE reassessment_id = %s",
        (new_date, reassessment_id),
    )


def cancel(reassessment_id):
    """Cancel an open reassessment (e.g. the third party is no longer used)."""
    _open_row(reassessment_id)
    execute(
        "UPDATE Reassessment SET status = %s WHERE reassessment_id = %s",
        (CANCELLED, reassessment_id),
    )
