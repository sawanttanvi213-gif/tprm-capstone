from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app import reassessment
from app.auth import RISK_MANAGER, restrict_blueprint

reassessments_bp = Blueprint("reassessments", __name__)

# Risk Managers manage reassessments; Admin can view (GET) like other pages
restrict_blueprint(reassessments_bp, RISK_MANAGER)


# --- Reassessments page: every open schedule with its alert ---
@reassessments_bp.route("/")
def list_reassessments():
    rows = reassessment.open_reassessments()
    counts = {reassessment.OVERDUE: 0, reassessment.DUE_SOON: 0}
    for row in rows:
        if row["level"] in counts:
            counts[row["level"]] += 1
    return render_template(
        "reassessments/list.html",
        rows=rows,
        counts=counts,
        intervals=reassessment.INTERVAL_MONTHS,
        due_soon_days=reassessment.DUE_SOON_DAYS,
        today=date.today().isoformat(),
    )


# --- Move a reassessment to another date ---
@reassessments_bp.route("/<int:reassessment_id>/reschedule", methods=["POST"])
def reschedule(reassessment_id):
    try:
        new_date = date.fromisoformat((request.form.get("scheduled_date") or "").strip())
    except ValueError:
        flash("Please choose a valid date.", "danger")
        return redirect(url_for("reassessments.list_reassessments"))

    try:
        reassessment.reschedule(reassessment_id, new_date)
        flash(f"Reassessment moved to {new_date:%b %d, %Y}.", "success")
    except reassessment.ReassessmentError as e:
        flash(str(e), "danger")
    return redirect(url_for("reassessments.list_reassessments"))


# --- Cancel a reassessment ---
@reassessments_bp.route("/<int:reassessment_id>/cancel", methods=["POST"])
def cancel(reassessment_id):
    try:
        reassessment.cancel(reassessment_id)
        flash("Reassessment cancelled.", "info")
    except reassessment.ReassessmentError as e:
        flash(str(e), "danger")
    return redirect(url_for("reassessments.list_reassessments"))
