"""Mitigation actions on the review page (Issue #49).

Reuses the dashboard test harness (disposable SQLite database, real routes).
Run with the rest of the suite:
    python -m unittest discover -s tests -v
"""
from datetime import date
import unittest

try:
    from tests import test_dashboard
except ImportError:  # run from inside tests/
    import test_dashboard


class MitigationTests(test_dashboard.DashboardTests):
    # Don't re-run the inherited dashboard tests here
    for _name in dir(test_dashboard.DashboardTests):
        if _name.startswith("test_"):
            locals()[_name] = None
    del _name

    def setUp(self):
        super().setUp()
        self.seed_assignment("Assessed")
        self.assessment_id = self.execute(
            "INSERT INTO Assessment (instance_id, reviewer_id, assessment_status) VALUES (1, 4, 'Completed')")
        self.execute("INSERT INTO RiskScore (assessment_id, score, risk_tier) VALUES (%s, 75, 'High')",
                     (self.assessment_id,))
        self.reviewer = self.login("reviewer@example.test")

    def create(self, client=None, **form):
        data = {"action_description": "Enforce MFA", "owner": "Vendor IT",
                "due_date": "2026-12-31", "status": "Not Started"}
        data.update(form)
        return (client or self.reviewer).post(
            f"/mitigations/assessment/{self.assessment_id}/create", data=data)

    def actions(self):
        return self.query_all("SELECT * FROM MitigationAction ORDER BY mitigation_id")

    def test_reviewer_creates_and_updates_mitigation(self):
        response = self.create()
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/reviews/1#mitigation-actions"))
        [action] = self.actions()
        self.assertEqual((action["action_description"], action["status"]), ("Enforce MFA", "Not Started"))
        self.assertIsNone(action["completion_date"])
        self.assertIn("Enforce MFA", self.reviewer.get("/reviews/1").get_data(as_text=True))

        self.reviewer.post(f"/mitigations/{action['mitigation_id']}/update",
                           data={"action_description": "Enforce MFA everywhere", "status": "Completed"})
        [action] = self.actions()
        self.assertEqual((action["action_description"], action["status"]), ("Enforce MFA everywhere", "Completed"))
        self.assertEqual(str(action["completion_date"]), date.today().isoformat())

        # Reopening clears the completion date
        self.reviewer.post(f"/mitigations/{action['mitigation_id']}/update",
                           data={"action_description": "Enforce MFA everywhere", "status": "In Progress"})
        self.assertIsNone(self.actions()[0]["completion_date"])

    def test_invalid_mitigations_are_rejected(self):
        page = self.create(action_description="   ").headers["Location"]
        self.assertEqual(self.actions(), [])
        self.assertIn("Action description is required",
                      self.reviewer.get(page).get_data(as_text=True))
        self.create(status="Bogus")
        self.assertEqual(self.actions(), [])

    def test_unknown_records_redirect_to_dashboard(self):
        for url in ("/mitigations/assessment/999/create", "/mitigations/999/update"):
            response = self.reviewer.post(url, data={"action_description": "x"})
            self.assertEqual(response.status_code, 302, url)
            self.assertEqual(response.headers["Location"], "/")

    def test_only_reviewers_change_mitigations(self):
        for email in ("admin@example.test", "submitter@example.test"):
            self.assertEqual(self.create(client=self.login(email)).status_code, 403, email)
        self.assertEqual(self.create(client=self.client).status_code, 403)  # Risk Manager
        self.assertEqual(self.actions(), [])


if __name__ == "__main__":
    unittest.main()
