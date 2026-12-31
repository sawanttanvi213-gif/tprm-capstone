"""Reassessment scheduling, reminders and alerts (Issue #58).

Reuses the dashboard test harness (disposable SQLite database, real routes).
Run with the rest of the suite:
    python -m unittest discover -s tests -v
"""
from datetime import date, timedelta
import re
import unittest

try:
    from tests import test_dashboard
except ImportError:  # run from inside tests/
    import test_dashboard

from app import reassessment

TODAY = date.today()


class ReassessmentTests(test_dashboard.DashboardTests):
    # Don't re-run the inherited dashboard tests here
    for _name in dir(test_dashboard.DashboardTests):
        if _name.startswith("test_"):
            locals()[_name] = None
    del _name

    # --- helpers ---
    def seed_assessed(self, instance_id=1, tier="High", score=80):
        """A questionnaire at Assessed with a stored risk score."""
        self.seed_assignment("Assessed", instance_id)
        assessment_id = self.execute(
            "INSERT INTO Assessment (instance_id, reviewer_id, assessment_status) VALUES (%s, 4, 'Completed')",
            (instance_id,))
        if tier:
            self.execute("INSERT INTO RiskScore (assessment_id, score, risk_tier) VALUES (%s, %s, %s)",
                         (assessment_id, score, tier))
        return assessment_id

    def complete(self, instance_id=1):
        response = self.client.post(f"/workflow/api/{instance_id}/status", json={"status": "Completed"})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))

    def schedules(self, status=None):
        sql = "SELECT * FROM Reassessment"
        rows = self.query_all(sql + (" WHERE status = %s" if status else "") + " ORDER BY reassessment_id",
                              (status,) if status else None)
        return rows

    def add_schedule(self, days_from_today, third_party_id=1):
        return self.execute(
            "INSERT INTO Reassessment (third_party_id, scheduled_date, status) VALUES (%s, %s, 'Scheduled')",
            (third_party_id, TODAY + timedelta(days=days_from_today)))

    # --- date rules ---
    def test_add_months_clamps_to_month_end(self):
        self.assertEqual(reassessment.add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(reassessment.add_months(date(2026, 8, 31), 6), date(2027, 2, 28))
        self.assertEqual(reassessment.add_months(date(2026, 11, 15), 24), date(2028, 11, 15))

    def test_interval_follows_risk_tier(self):
        start = date(2026, 10, 31)
        self.assertEqual(reassessment.next_date_for_tier("High", start), date(2027, 4, 30))
        self.assertEqual(reassessment.next_date_for_tier("Medium", start), date(2027, 10, 31))
        self.assertEqual(reassessment.next_date_for_tier("Low", start), date(2028, 10, 31))
        self.assertIsNone(reassessment.next_date_for_tier(None, start))

    def test_alert_levels(self):
        days = reassessment.DUE_SOON_DAYS
        self.assertEqual(reassessment.alert_level(TODAY - timedelta(days=1), TODAY), "Overdue")
        self.assertEqual(reassessment.alert_level(TODAY, TODAY), "Due soon")
        self.assertEqual(reassessment.alert_level(TODAY + timedelta(days=days), TODAY), "Due soon")
        self.assertEqual(reassessment.alert_level(TODAY + timedelta(days=days + 1), TODAY), "Scheduled")
        row = reassessment.describe({"scheduled_date": TODAY - timedelta(days=3)}, TODAY)
        self.assertEqual(row["message"], "Overdue by 3 days")

    # --- scheduling ---
    def test_completing_schedules_by_tier(self):
        assessment_id = self.seed_assessed(tier="High")
        self.complete()
        [row] = self.schedules()
        self.assertEqual(row["status"], "Scheduled")
        self.assertEqual(row["third_party_id"], 1)
        self.assertEqual(row["previous_assessment_id"], assessment_id)
        self.assertEqual(row["scheduled_date"], reassessment.add_months(TODAY, 6))

    def test_new_assessment_closes_the_open_reminder(self):
        self.seed_assessed(1, tier="High")
        self.complete(1)
        self.seed_assessed(2, tier="Low", score=10)
        self.complete(2)
        closed = self.schedules("Completed")
        open_ = self.schedules("Scheduled")
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["completed_date"], TODAY)
        self.assertEqual(len(open_), 1)
        self.assertEqual(open_[0]["scheduled_date"], reassessment.add_months(TODAY, 24))

    def test_no_risk_tier_means_no_schedule(self):
        self.seed_assessed(tier=None)
        self.complete()
        self.assertEqual(self.schedules(), [])

    def test_only_completed_triggers_scheduling(self):
        self.seed_assessed()
        self.assertEqual(self.schedules(), [])

    # --- alerts on pages ---
    def test_alerts_on_page_dashboard_and_navbar(self):
        self.seed_assignment()
        self.add_schedule(-5)   # overdue
        self.add_schedule(10)   # due soon
        self.add_schedule(200)  # scheduled
        html = self.client.get("/reassessments/").get_data(as_text=True)
        self.assertIn("Overdue by 5 days", html)
        self.assertIn("Due in 10 days", html)
        self.assertIn("Start Reassessment", html)
        self.assertIn('href="/assignments/?third_party_id=1"', html)
        # Navbar badge counts overdue + due soon
        self.assertRegex(html, r'Reassessments\s*<span class="badge[^"]*"[^>]*>2</span>')
        # Dashboard banner and panel labels
        html = self.dashboard()
        self.assertIn("Reassessment reminder:", html)
        self.assertIn("1 overdue, 1 due in the next 30 days", html)
        self.assertEqual([r["level"] for r in self.context["reassessments"]], ["Overdue", "Due soon", "Scheduled"])

    def test_no_banner_when_nothing_due(self):
        self.seed_assignment()
        self.add_schedule(200)
        html = self.dashboard()
        self.assertNotIn("Reassessment reminder:", html)
        self.assertNotRegex(html, r'Reassessments\s*<span class="badge')

    # --- manager actions ---
    def test_reschedule_and_cancel(self):
        self.seed_assignment()
        rid = self.add_schedule(-5)
        new = (TODAY + timedelta(days=60)).isoformat()
        r = self.client.post(f"/reassessments/{rid}/reschedule", data={"scheduled_date": new})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(str(self.schedules()[0]["scheduled_date"]), new)

        r = self.client.post(f"/reassessments/{rid}/reschedule", data={"scheduled_date": "not-a-date"}, follow_redirects=True)
        self.assertIn("Please choose a valid date", r.get_data(as_text=True))

        self.client.post(f"/reassessments/{rid}/cancel")
        self.assertEqual(self.schedules()[0]["status"], "Cancelled")
        html = self.client.get("/reassessments/").get_data(as_text=True)
        self.assertIn("No reassessments scheduled yet", html)

        r = self.client.post(f"/reassessments/{rid}/cancel", follow_redirects=True)
        self.assertIn("Only scheduled reassessments can be changed", r.get_data(as_text=True))
        r = self.client.post("/reassessments/999/cancel", follow_redirects=True)
        self.assertIn("Reassessment not found", r.get_data(as_text=True))

    # --- who can see / change it ---
    def test_role_access(self):
        self.seed_assignment()
        rid = self.add_schedule(-1)
        for email in ("submitter@example.test", "reviewer@example.test"):
            client = self.login(email)
            self.assertEqual(client.get("/reassessments/").status_code, 403)
            self.assertNotIn("/reassessments/", client.get("/").get_data(as_text=True))
        admin = self.login("admin@example.test")
        html = admin.get("/reassessments/").get_data(as_text=True)
        self.assertIn("Overdue by 1 day", html)
        self.assertNotIn("third_party_id=1", html)  # view only: no action buttons
        self.assertNotIn("/cancel", html)
        self.assertEqual(admin.post(f"/reassessments/{rid}/cancel").status_code, 403)
        self.assertEqual(self.schedules()[0]["status"], "Scheduled")

    def test_escapes_third_party_name(self):
        self.seed_assignment()
        self.execute("UPDATE ThirdParty SET name='<b>x</b>' WHERE third_party_id=1")
        self.add_schedule(5)
        html = self.client.get("/reassessments/").get_data(as_text=True)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)


if __name__ == "__main__":
    unittest.main()
