"""Weighted risk scoring set in the questionnaire builder (Issue #7).

Reuses the dashboard test harness (disposable SQLite database, real routes).
Run with the rest of the suite:
    python -m unittest discover -s tests -v
"""
from contextlib import contextmanager
import unittest
from unittest.mock import patch

from app import risk

try:
    from tests import test_dashboard
except ImportError:  # run from inside tests/
    import test_dashboard


def section(name, weight, *questions):
    return {"section_name": name, "weight": weight, "questions": list(questions)}


def choice(text, weight, *options, required=True):
    """options are (text, risk value) pairs"""
    return {
        "question_text": text, "question_type": "radio", "required": required, "weight": weight,
        "options": [{"option_text": t, "score_value": v} for t, v in options],
    }


def text_question(text, weight, required=True):
    return {"question_text": text, "question_type": "textarea", "required": required,
            "weight": weight, "options": []}


def payload(*sections, medium=40, high=70, name="Weighted questionnaire"):
    return {"template_name": name, "description": "", "medium_threshold": medium,
            "high_threshold": high, "sections": list(sections)}


# Security 60%: MFA (50% of section = 30% of total), Controls text (50% = 30%)
# Continuity 40%: DR plan choice (100% = 40%), optional
# Company info 0%: not scored
VALID = payload(
    section("Security", 60,
            choice("Is MFA enforced?", 50, ("Yes", 0), ("No", 100)),
            text_question("Describe your access controls.", 50)),
    section("Continuity", 40,
            choice("Is the DR plan tested yearly?", 100, ("Yes", 10), ("No", 80), required=False)),
    section("Company info", 0, text_question("Company address", 0)),
)


class _Cursor:
    """Enough of a MySQL cursor for app.db.transaction() callers, on SQLite."""

    def __init__(self, conn):
        self.cursor = conn.cursor()

    def execute(self, sql, params=()):
        self.cursor.execute(sql.replace("%s", "?").replace(" FOR UPDATE", ""), params)

    def fetchone(self):
        row = self.cursor.fetchone()
        return dict(row) if row else None

    @property
    def lastrowid(self):
        return self.cursor.lastrowid


class WeightedScoringTests(test_dashboard.DashboardTests):
    # Don't re-run the inherited dashboard tests here
    for _name in dir(test_dashboard.DashboardTests):
        if _name.startswith("test_"):
            locals()[_name] = None
    del _name

    def setUp(self):
        super().setUp()
        # The builder writes through app.db.transaction(); point it at SQLite too
        from app.routes import questionnaires

        @contextmanager
        def transaction():
            with self.connection() as conn:
                yield _Cursor(conn)

        for name, replacement in (
            ("query_all", self.query_all), ("query_one", self.query_one),
            ("execute", self.execute), ("transaction", transaction),
        ):
            patcher = patch.object(questionnaires, name, side_effect=replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.execute("INSERT INTO ThirdParty (third_party_id,name) VALUES (1,'Test Vendor')")

    # --- helpers ---

    def save_template(self, data=VALID):
        response = self.client.post("/questionnaires/api/templates", json=data)
        return response.status_code, response.get_json()

    def error_for(self, data):
        status, body = self.save_template(data)
        self.assertEqual(status, 400, body)
        return body["error"]

    def question_ids(self, template_id):
        template = self.client.get(f"/questionnaires/api/templates/{template_id}").get_json()
        return {q["question_text"]: q for s in template["sections"] for q in s["questions"]}

    def assign_and_approve(self, template_id, answers):
        """answers maps question text -> option text (choice) or answer text"""
        response = self.client.post("/assignments/api", json={
            "template_id": template_id, "third_party_id": 1, "assigned_to": 3})
        self.assertEqual(response.status_code, 201, response.get_json())
        instance_id = response.get_json()["instance_id"]
        questions = self.question_ids(template_id)
        for text, answer in answers.items():
            question = questions[text]
            option = next((o for o in question["options"] if o["option_text"] == answer), None)
            self.execute(
                "INSERT INTO Response (instance_id,question_id,response_value,selected_option_id) "
                "VALUES (%s,%s,%s,%s)",
                (instance_id, question["question_id"],
                 None if option else answer, option["option_id"] if option else None),
            )
        self.execute("UPDATE QuestionnaireInstance SET status='Approved' WHERE instance_id=%s", (instance_id,))
        return instance_id, questions

    # --- builder: saving weights ---

    def test_builder_saves_and_returns_weights_risk_values_and_tiers(self):
        status, body = self.save_template()
        self.assertEqual(status, 201, body)
        template = self.client.get(f"/questionnaires/api/templates/{body['template_id']}").get_json()
        self.assertEqual((template["medium_threshold"], template["high_threshold"]), (40, 70))
        self.assertEqual([s["weight"] for s in template["sections"]], [60, 40, 0])
        security = template["sections"][0]["questions"]
        self.assertEqual([q["weight"] for q in security], [50, 50])
        self.assertEqual([(o["option_text"], o["score_value"]) for o in security[0]["options"]],
                         [("Yes", 0), ("No", 100)])
        self.assertEqual(template["scoring_errors"], [])
        listed = self.client.get("/questionnaires/api/templates").get_json()
        self.assertTrue(listed[0]["scoring_ready"])

    def test_builder_rejects_incomplete_or_invalid_weights(self):
        mfa = choice("MFA?", 100, ("Yes", 0), ("No", 100))
        cases = {
            "Section weights add up to 90%, not 100%": payload(section("A", 90, mfa)),
            "question weights add up to 60%, not 100%": payload(
                section("A", 100, choice("MFA?", 60, ("Yes", 0), ("No", 100)))),
            "give every answer option a risk value": payload(
                section("A", 100, choice("MFA?", 100, ("Yes", 0), ("No", None)))),
            "enter a section weight": payload(section("A", None, mfa)),
            "its questions can't carry weight": payload(
                section("A", 100, mfa), section("B", 0, text_question("Notes", 10))),
            "Add at least one section": payload(),
            "Medium must start above 0": payload(section("A", 100, mfa), medium=70, high=40),
            "Set the lowest score": payload(section("A", 100, mfa), medium=None),
            "must be between 0 and 100": payload(section("A", 150, mfa)),
            "must be a number": payload(section("A", "lots", mfa)),
        }
        for expected, data in cases.items():
            with self.subTest(expected):
                self.assertIn(expected, self.error_for(data))
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM QuestionnaireTemplate")["n"], 0)

    def test_unweighted_question_options_dont_need_risk_values(self):
        status, body = self.save_template(payload(section(
            "A", 100,
            choice("MFA?", 100, ("Yes", 0), ("No", 100)),
            choice("Preferred contact method", 0, ("Email", None), ("Phone", None)),
        )))
        self.assertEqual(status, 201, body)

    def test_new_version_keeps_weights_and_tiers(self):
        _, body = self.save_template(payload(*VALID["sections"], medium=25, high=90))
        version = self.client.post(f"/questionnaires/api/templates/{body['template_id']}/versions", json={})
        self.assertEqual(version.status_code, 201)
        copied = self.client.get(f"/questionnaires/api/templates/{version.get_json()['template_id']}").get_json()
        self.assertEqual((copied["medium_threshold"], copied["high_threshold"]), (25, 90))
        self.assertEqual([s["weight"] for s in copied["sections"]], [60, 40, 0])
        self.assertEqual(copied["sections"][1]["questions"][0]["options"][1]["score_value"], 80)

    # --- assigning ---

    def test_templates_without_scoring_cant_be_assigned(self):
        # A template made before weighted scoring: no thresholds or weights
        self.execute("INSERT INTO QuestionnaireTemplate (template_id,template_name) VALUES (50,'Old template')")
        self.execute("INSERT INTO Section (section_id,template_id,section_name) VALUES (50,50,'Old')")
        options = self.client.get("/assignments/api/options").get_json()
        self.assertNotIn(50, [t["template_id"] for t in options["templates"]])
        response = self.client.post("/assignments/api", json={"template_id": 50, "third_party_id": 1})
        self.assertEqual(response.status_code, 400)
        self.assertIn("risk scoring isn't set up", response.get_json()["error"])
        self.assertIsNone(self.query_one("SELECT * FROM QuestionnaireInstance"))

        _, body = self.save_template()
        options = self.client.get("/assignments/api/options").get_json()
        self.assertEqual([t["template_id"] for t in options["templates"]], [body["template_id"]])

    # --- reviewing ---

    def test_weighted_total_from_options_reviewer_scores_and_unanswered(self):
        _, body = self.save_template()
        instance_id, questions = self.assign_and_approve(body["template_id"], {
            "Is MFA enforced?": "No",                                    # 100 x 30% = 30
            "Describe your access controls.": "Shared admin password",  # reviewer 40 x 30% = 12
            "Company address": "1 Main St",                              # not scored
            # DR plan left unanswered                                    # 100 x 40% = 40
        })
        reviewer = self.login("reviewer@example.test")
        page = reviewer.get(f"/reviews/{instance_id}").get_data(as_text=True)
        controls_id = questions["Describe your access controls."]["question_id"]
        self.assertIn(f'name="score_{controls_id}"', page)
        self.assertIn("No answer (counted as highest risk)", page)
        score_table = page[page.index('id="scoreTable"'):page.index("</table>", page.index('id="scoreTable"'))]
        self.assertNotIn("Company address", score_table)  # 0% weight: not scored
        # Only the text answer takes a reviewer score; option questions can't be overridden
        mfa_id = questions["Is MFA enforced?"]["question_id"]
        self.assertNotIn(f'name="score_{mfa_id}"', page)

        reviewer.post(f"/reviews/{instance_id}/assessment",
                      data={f"score_{controls_id}": "40", f"score_{mfa_id}": "0", "overall_notes": "Weak MFA"})
        result = self.query_one("SELECT score, risk_tier, rationale FROM RiskScore")
        self.assertEqual((result["score"], result["risk_tier"]), (82, "High"))
        self.assertIn("Low below 40, Medium 40 to below 70, High 70 and up", result["rationale"])
        self.assertEqual(
            self.query_all("SELECT question_id, score, scored_by FROM QuestionScore"),
            [{"question_id": controls_id, "score": 40, "scored_by": 4}],
        )
        self.assertEqual(self.query_one(
            "SELECT status FROM QuestionnaireInstance WHERE instance_id=%s", (instance_id,))["status"], "Assessed")

        # Rescoring the text answer keeps one QuestionScore row and adds RiskScore history
        reviewer.post(f"/reviews/{instance_id}/assessment", data={f"score_{controls_id}": "0"})
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM QuestionScore")["n"], 1)
        latest = self.query_one("SELECT score, risk_tier FROM RiskScore ORDER BY risk_score_id DESC")
        self.assertEqual((latest["score"], latest["risk_tier"]), (70, "High"))
        self.assertIn(f'value="0"', reviewer.get(f"/reviews/{instance_id}").get_data(as_text=True))

    def test_template_thresholds_set_the_tier(self):
        _, body = self.save_template(payload(*VALID["sections"], medium=50, high=90))
        instance_id, questions = self.assign_and_approve(body["template_id"], {
            "Is MFA enforced?": "Yes",                        # 0
            "Describe your access controls.": "SSO and MFA",  # reviewer 50 x 30% = 15
            "Is the DR plan tested yearly?": "No",            # 80 x 40% = 32
        })
        reviewer = self.login("reviewer@example.test")
        controls_id = questions["Describe your access controls."]["question_id"]
        reviewer.post(f"/reviews/{instance_id}/assessment", data={f"score_{controls_id}": "50"})
        result = self.query_one("SELECT score, risk_tier FROM RiskScore")
        self.assertEqual((result["score"], result["risk_tier"]), (47, "Low"))

    def test_text_answers_must_be_scored(self):
        _, body = self.save_template()
        instance_id, _ = self.assign_and_approve(body["template_id"], {
            "Is MFA enforced?": "Yes", "Describe your access controls.": "SSO"})
        reviewer = self.login("reviewer@example.test")
        page = reviewer.post(f"/reviews/{instance_id}/assessment", data={}, follow_redirects=True)
        self.assertIn("Describe your access controls.", page.get_data(as_text=True))
        self.assertIn("enter a score from 0 to 100", page.get_data(as_text=True))
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM RiskScore")["n"], 0)
        self.assertEqual(self.query_one(
            "SELECT status FROM QuestionnaireInstance WHERE instance_id=%s", (instance_id,))["status"], "Approved")

    def test_questionnaire_from_unweighted_template_cant_be_scored(self):
        self.execute("INSERT INTO QuestionnaireTemplate (template_id,template_name) VALUES (50,'Old template')")
        self.execute("INSERT INTO QuestionnaireInstance (instance_id,template_id,third_party_id,status) "
                     "VALUES (9,50,1,'Approved')")
        reviewer = self.login("reviewer@example.test")
        page = reviewer.get("/reviews/9").get_data(as_text=True)
        self.assertIn("Risk scoring isn't set up", page)
        self.assertNotIn("Save Risk Score", page)
        page = reviewer.post("/reviews/9/assessment", data={}, follow_redirects=True).get_data(as_text=True)
        self.assertIn("doesn&#39;t have risk scoring set up", page)
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM RiskScore")["n"], 0)

    def test_scoring_rules_unit(self):
        self.assertEqual(risk.scoring_errors(VALID["sections"], 40, 70), [])
        # Weights within rounding of 100 are accepted (3 x 33.33 + 33.34 style splits)
        thirds = section("A", 100, *[choice(f"Q{i}", w, ("Yes", 0)) for i, w in enumerate((33.33, 33.33, 33.34))])
        self.assertEqual(risk.scoring_errors([thirds], 40, 70), [])
        rows = [{"weight": 30, "score": 100}, {"weight": 30, "score": 40}, {"weight": 40, "score": 100}]
        self.assertEqual(risk.total_score(rows), 82)


if __name__ == "__main__":
    unittest.main()
