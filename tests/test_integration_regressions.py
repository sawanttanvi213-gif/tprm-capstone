"""Confirmed form/persistence regressions, using the disposable SQLite harness."""
from datetime import date
from unittest.mock import patch

try:
    from tests import test_dashboard
except ImportError:
    import test_dashboard

from app.routes import mitigations


class IntegrationRegressionTests(test_dashboard.DashboardTests):
    for _name in dir(test_dashboard.DashboardTests):
        if _name.startswith("test_"):
            locals()[_name] = None
    del _name

    def setUp(self):
        super().setUp()
        for name in ("query_one", "execute"):
            patcher = patch.object(mitigations, name, side_effect=getattr(self, name))
            patcher.start()
            self.addCleanup(patcher.stop)
        self.seed_assignment()
        self.execute("UPDATE QuestionnaireInstance SET assigned_to=3 WHERE instance_id=1")
        self.submitter = self.login("submitter@example.test")

    def test_clearing_draft_answer_persists_after_reopen(self):
        self.submitter.post("/responses/1", data={"action": "save", "question_1": "Old answer"})
        self.submitter.post("/responses/1", data={"action": "save", "question_1": ""})
        html = self.submitter.get("/responses/1").get_data(as_text=True)
        self.assertNotIn('value="Old answer"', html)
        self.assertIsNone(self.query_one("SELECT * FROM Response WHERE instance_id=1"))
        self.assertIn("Please answer all required", self.submitter.post(
            "/responses/1", data={"action": "submit", "question_1": ""}).get_data(as_text=True))
        self.assertEqual(self.query_one("SELECT status FROM QuestionnaireInstance WHERE instance_id=1")["status"], "In Progress")

    def test_invalid_choice_cannot_submit_or_partially_save(self):
        self.execute("UPDATE Question SET question_type='select' WHERE question_id=1")
        self.execute("INSERT INTO QuestionOption (question_id,option_text) VALUES (1,'Yes')")
        self.execute("INSERT INTO Question (question_id,section_id,question_text,question_type) VALUES (2,1,'Notes','text')")
        self.execute("INSERT INTO QuestionOption (question_id,option_text) VALUES (2,'Wrong question')")
        for action in ("save", "submit"):
            for choice in ("not-an-id", "99999", "2"):
                with self.subTest(action=action, choice=choice):
                    result = self.submitter.post("/responses/1", data={
                        "action": action, "question_1": choice, "question_2": "Must not persist"})
                    self.assertIn("valid option", result.get_data(as_text=True))
                    self.assertEqual(self.query_one("SELECT status FROM QuestionnaireInstance WHERE instance_id=1")["status"], "Assigned")
                    self.assertEqual(self.query_all("SELECT * FROM Response"), [])
        self.submitter.post("/responses/1", data={"action": "submit", "question_1": "1"})
        self.assertEqual(self.query_one("SELECT status FROM QuestionnaireInstance WHERE instance_id=1")["status"], "Submitted")

    def test_completed_mitigation_keeps_original_completion_date(self):
        self.execute("UPDATE QuestionnaireInstance SET status='Assessed' WHERE instance_id=1")
        aid = self.execute("INSERT INTO Assessment (instance_id,reviewer_id) VALUES (1,4)")
        reviewer = self.login("reviewer@example.test")
        payload = {"action_description": "Fix controls", "owner": "Owner", "due_date": "2027-01-01", "status": "Completed"}
        reviewer.post(f"/mitigations/assessment/{aid}/create", data=payload)
        mid = self.query_one("SELECT mitigation_id FROM MitigationAction")["mitigation_id"]
        self.execute("UPDATE MitigationAction SET completion_date='2026-01-01'")
        reviewer.post(f"/mitigations/{mid}/update", data={**payload, "owner": "New owner"})
        row = self.query_one("SELECT * FROM MitigationAction")
        self.assertEqual(row["completion_date"], date(2026, 1, 1))
        self.assertEqual(row["owner"], "New owner")
        reviewer.post(f"/mitigations/{mid}/update", data={**payload, "status": "In Progress"})
        self.assertIsNone(self.query_one("SELECT completion_date FROM MitigationAction")["completion_date"])
        reviewer.post(f"/mitigations/{mid}/update", data=payload)
        self.assertEqual(self.query_one("SELECT completion_date FROM MitigationAction")["completion_date"], date.today())
