"""Dashboard regression tests using a disposable SQLite database.

Runs the real Flask routes and dashboard SQL with %s placeholders adapted to ?.
This verifies persisted workflow changes, not the MySQL driver/server. Run:
    python -m unittest discover -s tests -v
"""
from contextlib import contextmanager
import importlib
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from datetime import date, datetime

from flask import template_rendered
from werkzeug.security import generate_password_hash

from app import create_app
from app import workflow
from app.routes import main

sqlite3.register_converter("date", lambda value: date.fromisoformat(value.decode()))
sqlite3.register_converter("datetime", lambda value: datetime.fromisoformat(value.decode()))

# One user per role; every page now requires a login (see app/auth.py)
PASSWORD = "Password123!"
PASSWORD_HASH = generate_password_hash(PASSWORD)
USERS = (
    (1, "Admin", "admin@example.test", "Admin"),
    (2, "Manager", "manager@example.test", "Risk Manager"),
    (3, "Submitter", "submitter@example.test", "Risk Submitter"),
    (4, "Reviewer", "reviewer@example.test", "Risk Reviewer"),
)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_path = Path(self.temp.name) / "dashboard.sqlite"
        # Use the checked-in columns and foreign keys, omitting MySQL-only
        # dump/index/collation options. No user database or sample data is touched.
        schema = Path(__file__).resolve().parents[1] / "database/schema.sql"
        with self.connection() as conn:
            for name, body in re.findall(r"CREATE TABLE `(\w+)` \((.*?)\) ENGINE", schema.read_text(), re.S):
                lines = []
                for line in body.splitlines():
                    line = line.strip().rstrip(",")
                    if not line or line.startswith(("KEY ", "UNIQUE KEY ")):
                        continue
                    line = re.sub(r"COLLATE \w+", "", line)
                    line = line.replace("AUTO_INCREMENT", "").replace("ON UPDATE CURRENT_TIMESTAMP", "")
                    line = re.sub(r"\bint\b", "INTEGER", line)
                    lines.append(line)
                conn.execute(f'CREATE TABLE "{name}" ({", ".join(lines)})')
        self.app = create_app("production")
        self.app.config.update(TESTING=True)
        self.context = {}

        def capture(sender, template, context, **extra):
            self.context = context

        template_rendered.connect(capture, self.app, weak=False)
        self.addCleanup(template_rendered.disconnect, capture, self.app)
        for module_name in (
            "app.routes.main", "app.routes.assignments", "app.routes.responses",
            "app.routes.reviews", "app.routes.workflow", "app.workflow", "app.auth", "app.risk",
            "app.reassessment", "app.routes.mitigations",
        ):
            module = importlib.import_module(module_name)
            for name in ("query_all", "query_one", "execute"):
                if hasattr(module, name):
                    patcher = patch.object(module, name, side_effect=getattr(self, name))
                    patcher.start()
                    self.addCleanup(patcher.stop)

        for user in USERS:
            self.execute(
                "INSERT INTO User (user_id,name,email,role,password_hash) VALUES (%s,%s,%s,%s,%s)",
                user + (PASSWORD_HASH,),
            )
        # Dashboard checks run as the Risk Manager unless a test logs in as another role
        self.client = self.login("manager@example.test")

    def login(self, email):
        client = self.app.test_client()
        response = client.post("/login", data={"email": email, "password": PASSWORD})
        self.assertEqual(response.status_code, 302, f"login failed for {email}")
        return client

    @contextmanager
    def connection(self):
        """Commit on success and always close (sqlite3's own `with` only commits)."""
        conn = sqlite3.connect(self.db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        # MySQL's DATE_FORMAT(value, '%Y-%m-%d'), used by the workflow API
        conn.create_function("DATE_FORMAT", 2, lambda value, _fmt: str(value)[:10] if value else None)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def query_all(self, sql, params=None):
        with self.connection() as conn:
            rows = [dict(row) for row in conn.execute(sql.replace("%s", "?"), params or ())]
        # SQLite aggregates lose declared date types; MySQL returns datetime.
        for row in rows:
            if isinstance(row.get("review_date"), str):
                row["review_date"] = datetime.fromisoformat(row["review_date"])
        return rows

    def query_one(self, sql, params=None):
        rows = self.query_all(sql, params)
        return rows[0] if rows else None

    def execute(self, sql, params=None):
        with self.connection() as conn:
            cursor = conn.execute(sql.replace("%s", "?"), params or ())
            return cursor.lastrowid

    def seed_assignment(self, status="Assigned", instance_id=1):
        self.execute("INSERT OR IGNORE INTO ThirdParty (third_party_id,name) VALUES (1,'Test Vendor')")
        # One text question carrying all the weight, so its reviewer score is the total score
        self.execute("INSERT OR IGNORE INTO QuestionnaireTemplate (template_id,template_name,medium_threshold,high_threshold) VALUES (1,'Test Questionnaire',40,70)")
        self.execute("INSERT OR IGNORE INTO Section (section_id,template_id,section_name,weight) VALUES (1,1,'Controls',100)")
        self.execute("INSERT OR IGNORE INTO Question (question_id,section_id,question_text,question_type,required,weight) VALUES (1,1,'Describe controls','text',1,100)")
        self.execute("INSERT INTO QuestionnaireInstance (instance_id,template_id,third_party_id,status) VALUES (%s,1,1,%s)", (instance_id, status))

    def dashboard(self, path="/", client=None):
        response = (client or self.client).get(path)
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def test_dashboard_requires_login(self):
        response = self.app.test_client().get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_empty_database_is_distinct_from_unavailable_database(self):
        html = self.dashboard()
        self.assertIn("No questionnaires assigned yet", html)
        self.assertEqual(self.context["stats"]["instances"], 0)
        self.assertTrue(all(n == 0 for n in self.context["counts"].values()))
        self.assertIn("No reassessments scheduled", html)
        self.assertNotIn("Dashboard data unavailable", html)
        with self.assertLogs(self.app.logger, level="ERROR"), patch.object(main, "query_all", side_effect=RuntimeError("private connection details")):
            html = self.dashboard()
        self.assertIn("Dashboard data unavailable", html)
        self.assertNotIn("No questionnaires assigned yet", html)
        self.assertNotIn("private connection details", html)
        self.assertIsNone(self.context["stats"])

    def test_every_status_and_legacy_normalization(self):
        for number, status in enumerate(workflow.STATUSES + ["Draft", None, ""], start=1):
            self.seed_assignment(status, number)
        self.dashboard()
        self.assertEqual(self.context["counts"]["Assigned"], 4)
        for status in workflow.STATUSES[1:]:
            self.assertEqual(self.context["counts"][status], 1)
        self.assertEqual(self.context["stats"]["instances"], len(workflow.STATUSES) + 3)

    def test_filter_matches_normalized_status_and_counts_remain_global(self):
        self.seed_assignment("Draft")
        self.seed_assignment("Under Review", 2)
        self.dashboard("/?status=Assigned")
        self.assertEqual([item["instance_id"] for item in self.context["items"]], [1])
        self.assertEqual(self.context["counts"]["Under Review"], 1)
        self.assertEqual(self.context["stats"]["instances"], 2)
        self.assertIn("No questionnaires match Completed", self.dashboard("/?status=Completed"))
        self.assertEqual(self.client.get("/?status=invalid").status_code, 400)
        self.assertEqual(self.client.get("/?status=Submitted%27%20OR%201%3D1").status_code, 400)

    def test_unknown_saved_status_is_visible_and_filterable(self):
        self.seed_assignment("Legacy status")
        self.dashboard("/?status=Legacy+status")
        self.assertEqual(self.context["counts"]["Legacy status"], 1)
        self.assertEqual(len(self.context["items"]), 1)
        self.assertFalse(self.context["items"][0]["can_review"])

    def test_missing_results_do_not_infer_score_from_assessed_status(self):
        self.seed_assignment("Assessed")
        html = self.dashboard()
        self.assertIn("Not assessed", html)
        self.assertEqual(self.context["stats"]["assessments"], 0)
        self.assertEqual(self.context["risk_counts"], {})
        self.assertIsNone(self.context["items"][0]["score"])
        self.execute("INSERT INTO Assessment (assessment_id,instance_id,reviewer_id) VALUES (1,1,4)")
        html = self.dashboard()
        self.assertIn("Assessment: In Progress", html)
        self.assertIn("no risk result recorded", html)

    def test_latest_assessment_and_score_do_not_duplicate_assignment(self):
        self.seed_assignment("Completed")
        for assessment_id, when in ((1, "2026-01-01 00:00:00"), (2, "2026-02-01 00:00:00"), (3, "2026-02-01 00:00:00")):
            self.execute("INSERT INTO Assessment (assessment_id,instance_id,reviewer_id,assessment_date,assessment_status,overall_notes) VALUES (%s,1,4,%s,'Completed','Saved result')", (assessment_id, when))
        self.execute("INSERT INTO RiskScore (risk_score_id,assessment_id,score,risk_tier) VALUES (1,2,99,'High')")
        self.execute("INSERT INTO RiskScore (risk_score_id,assessment_id,score,risk_tier) VALUES (2,3,10,'Medium')")
        self.execute("INSERT INTO RiskScore (risk_score_id,assessment_id,score,risk_tier) VALUES (3,3,0,'Low')")
        for review_id, status in ((1, "Completed"), (2, "In Progress")):
            self.execute("INSERT INTO Review (review_id,instance_id,reviewer_id,review_status) VALUES (%s,1,4,%s)", (review_id, status))
        html = self.dashboard()
        self.assertEqual(len(self.context["items"]), 1)
        item = self.context["items"][0]
        self.assertEqual(item["assessment_id"], 3)
        self.assertEqual(item["score"], 0)
        self.assertEqual(item["completed_reviews"], 1)
        self.assertEqual(item["review_count"], 2)
        self.assertEqual(self.context["risk_counts"], {"Low": 1})
        self.assertEqual(self.context["stats"]["assessments"], 3)
        self.assertIn("Score: 0", html)
        self.assertIn("1 of 2 reviews completed", html)

    def test_latest_unscored_assessment_does_not_reuse_old_score(self):
        self.seed_assignment("Under Review")
        self.execute("INSERT INTO Assessment (assessment_id,instance_id,reviewer_id,assessment_date) VALUES (1,1,4,'2026-01-01 00:00:00')")
        self.execute("INSERT INTO RiskScore (assessment_id,score,risk_tier) VALUES (1,80,'High')")
        self.execute("INSERT INTO Assessment (assessment_id,instance_id,reviewer_id,assessment_date) VALUES (2,1,4,'2026-02-01 00:00:00')")
        self.dashboard()
        self.assertIsNone(self.context["items"][0]["score"])
        self.assertEqual(self.context["risk_counts"], {})

    def test_links_dates_and_overdue_follow_existing_workflow(self):
        self.seed_assignment()
        self.execute("UPDATE QuestionnaireInstance SET due_date='2000-01-01' WHERE instance_id=1")
        html = self.dashboard()
        self.assertIn('href="/responses/1"', html)
        self.assertNotIn('href="/reviews/1"', html)
        self.assertIn("Response overdue", html)
        self.assertIn("Unassigned", html)
        self.execute("UPDATE QuestionnaireInstance SET status='Submitted', submission_date=CURRENT_TIMESTAMP WHERE instance_id=1")
        html = self.dashboard(client=self.login("reviewer@example.test"))
        self.assertIn('href="/reviews/1"', html)
        self.assertIn("Start review", html)
        self.assertNotIn("Response overdue", html)
        self.assertIsNotNone(self.context["items"][0]["submission_date"])

    def test_reassessment_panel_uses_only_saved_open_schedules(self):
        self.seed_assignment()
        for number in range(1, 7):
            self.execute("INSERT INTO Reassessment (third_party_id,scheduled_date) VALUES (1,%s)", (f"2027-01-0{number}",))
        self.execute("INSERT INTO Reassessment (third_party_id,scheduled_date,completed_date) VALUES (1,'2026-01-01','2026-01-02')")
        self.execute("INSERT INTO Reassessment (third_party_id,scheduled_date,status) VALUES (1,'2026-01-01','Cancelled')")
        self.dashboard()
        schedules = self.context["reassessments"]
        self.assertEqual(len(schedules), 5)
        self.assertEqual(schedules[0]["scheduled_date"], date(2027, 1, 1))

    def test_database_text_is_escaped(self):
        self.seed_assignment()
        self.execute("UPDATE ThirdParty SET name='<script>alert(1)</script>' WHERE third_party_id=1")
        html = self.dashboard()
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def seed_role_mix(self):
        """Two of Jordan's questionnaires (one unsubmitted) and one for someone else."""
        self.execute("INSERT INTO User (user_id,name,email,role) VALUES (5,'Other','other@example.test','Risk Submitter')")
        for instance_id, status, owner in ((1, "Assigned", 3), (2, "Submitted", 3), (3, "In Progress", 5), (4, "Completed", 5)):
            self.seed_assignment(status, instance_id)
            self.execute("UPDATE QuestionnaireInstance SET assigned_to=%s WHERE instance_id=%s", (owner, instance_id))

    def item_ids(self):
        return sorted(item["instance_id"] for item in self.context["items"])

    def test_manager_sees_everything_and_can_assign(self):
        self.seed_role_mix()
        html = self.dashboard()
        self.assertEqual(self.item_ids(), [1, 2, 3, 4])
        self.assertIn("Risk Manager Dashboard", html)
        self.assertIn("Assign Questionnaire", html)
        self.assertIn("Third Parties", html)
        self.assertIn("Upcoming / Overdue Reassessments", html)
        self.assertIn('href="/responses/2"', html)
        self.assertNotIn('href="/reviews/', html)
        # Managers can read a submitter's answers but not change them
        self.assertEqual(self.client.get("/responses/2").status_code, 200)
        self.assertEqual(self.client.post("/responses/1", data={"action": "save"}).status_code, 403)

    def test_submitter_sees_only_own_questionnaires(self):
        self.seed_role_mix()
        submitter = self.login("submitter@example.test")
        html = self.dashboard(client=submitter)
        self.assertEqual(self.item_ids(), [1, 2])
        self.assertEqual(self.context["counts"]["Assigned"], 1)
        self.assertEqual(self.context["counts"]["In Progress"], 0)
        self.assertIn("Risk Submitter Dashboard", html)
        self.assertIn("Open questionnaire", html)
        for hidden in ("Assign Questionnaire", "Assessment / Risk", "Risk Tier Breakdown",
                       "Upcoming / Overdue Reassessments", 'href="/reviews/', "Third Parties</div>"):
            self.assertNotIn(hidden, html)
        ids = [item["instance_id"] for item in submitter.get("/workflow/api").get_json()["items"]]
        self.assertEqual(sorted(ids), [1, 2])

    def test_reviewer_sees_only_submitted_questionnaires(self):
        self.seed_role_mix()
        reviewer = self.login("reviewer@example.test")
        html = self.dashboard(client=reviewer)
        self.assertEqual(self.item_ids(), [2, 4])
        self.assertEqual(list(self.context["counts"]), list(workflow.REVIEW_STAGES))
        self.assertIn("Risk Reviewer Dashboard", html)
        self.assertIn('href="/reviews/2"', html)
        self.assertIn("Start review", html)
        self.assertIn("Risk Tier Breakdown", html)
        for hidden in ("Assign Questionnaire", 'href="/responses/', "Upcoming / Overdue Reassessments"):
            self.assertNotIn(hidden, html)
        self.assertEqual(reviewer.get("/?status=Assigned").status_code, 400)
        ids = [item["instance_id"] for item in reviewer.get("/workflow/api").get_json()["items"]]
        self.assertEqual(sorted(ids), [2, 4])

    def test_admin_sees_everything_read_only(self):
        self.seed_role_mix()
        html = self.dashboard(client=self.login("admin@example.test"))
        self.assertEqual(self.item_ids(), [1, 2, 3, 4])
        self.assertIn("Admin Dashboard", html)
        self.assertNotIn("Assign Questionnaire", html)
        self.assertIn('href="/responses/1"', html)
        self.assertIn('href="/reviews/2"', html)

    def test_saved_end_to_end_workflow_appears_after_dashboard_reload(self):
        self.seed_assignment()
        self.execute("UPDATE QuestionnaireInstance SET assigned_to=3 WHERE instance_id=1")
        submitter = self.login("submitter@example.test")
        reviewer = self.login("reviewer@example.test")
        for action, expected in (("save", "In Progress"), ("submit", "Submitted")):
            response = submitter.post("/responses/1", data={"action": action, "question_1": "Saved answer"})
            self.assertEqual(response.status_code, 302)
            self.dashboard()
            self.assertEqual(self.context["items"][0]["status"], expected)
            self.assertEqual(self.context["counts"][expected], 1)
        response = reviewer.get("/reviews/1")
        self.assertEqual(response.status_code, 200)
        self.dashboard()
        self.assertEqual(self.context["items"][0]["status"], "Under Review")
        self.assertEqual(self.context["items"][0]["review_count"], 1)
        self.assertEqual(reviewer.post("/reviews/1", data={"comment_1": "Saved feedback"}).status_code, 302)
        self.dashboard()
        self.assertEqual(self.context["items"][0]["status"], "Under Review")
        # Assessed is no longer a manual step; the reviewer's risk score sets it
        self.assertEqual(self.client.post("/workflow/api/1/status", json={"status": "Assessed"}).status_code, 400)
        response = reviewer.post(
            "/reviews/1/decision", data={"decision": "approve"}
        )
        self.assertEqual(response.status_code, 302)
        self.dashboard()
        self.assertEqual(self.context["items"][0]["status"], "Approved")

        response = reviewer.post("/reviews/1/assessment", data={"score_1": "72", "overall_notes": "Weak access controls"})
        self.assertEqual(response.status_code, 302)
        html = self.dashboard()
        item = self.context["items"][0]
        self.assertEqual(item["status"], "Assessed")
        self.assertEqual(item["completed_reviews"], 1)
        self.assertEqual((item["score"], item["risk_tier"]), (72, "High"))
        self.assertEqual(self.context["risk_counts"], {"High": 1})
        self.assertIn("Risk tier: High", html)
        self.assertEqual(self.client.post("/workflow/api/1/status", json={"status": "Completed"}).status_code, 200)
        self.dashboard()
        self.assertEqual(self.context["items"][0]["status"], "Completed")
        self.assertEqual(self.context["counts"]["Completed"], 1)
        self.assertEqual(self.client.get("/").headers["Cache-Control"], "no-store")


    # --- Weighted risk scoring (app/risk.py; more in test_weighted_scoring.py) ---

    def answer(self, instance_id=1, text="Firewall, MFA, and annual audits"):
        self.execute(
            "INSERT INTO Response (instance_id,question_id,response_value) VALUES (%s,1,%s)",
            (instance_id, text),
        )

    def test_tier_thresholds_come_from_the_template(self):
        from app import risk
        for score, tier in ((0, "Low"), (39.9, "Low"), (40, "Medium"), (69, "Medium"), (70, "High"), (100, "High")):
            self.assertEqual(risk.tier_for(score, 40, 70), tier, score)
        for score, tier in ((24.99, "Low"), (25, "Medium"), (89.99, "Medium"), (90, "High")):
            self.assertEqual(risk.tier_for(score, 25, 90), tier, score)

    def test_reviewer_saves_and_updates_risk_score(self):
        self.seed_assignment("Approved")  # Issue #55: scoring starts after approval
        self.answer()
        reviewer = self.login("reviewer@example.test")
        page = reviewer.get("/reviews/1").get_data(as_text=True)
        self.assertIn("Total score", page)
        self.assertIn('name="score_1"', page)
        self.assertIn("Save Risk Score and Mark Assessed", page)
        reviewer.post("/reviews/1/assessment", data={"score_1": "35"})
        reviewer.post("/reviews/1/assessment", data={"score_1": "55", "overall_notes": "Rescored"})
        self.dashboard()
        item = self.context["items"][0]
        self.assertEqual(item["status"], "Assessed")
        self.assertEqual((item["score"], item["risk_tier"], item["overall_notes"]), (55, "Medium", "Rescored"))
        # One assessment per questionnaire; each save keeps its score as history
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM Assessment")["n"], 1)
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM RiskScore")["n"], 2)
        self.assertIn("Update Risk Score", reviewer.get("/reviews/1").get_data(as_text=True))

    def test_invalid_or_unauthorized_scores_are_rejected(self):
        self.seed_assignment("Under Review")  # Issue #55: scoring is blocked until approval
        self.answer()
        reviewer = self.login("reviewer@example.test")
        reviewer.get("/reviews/1")
        blocked = reviewer.post(
            "/reviews/1/assessment",
            data={"score_1": "50"},
            follow_redirects=True,
        )
        self.assertIn(
            "Approve the questionnaire before completing the risk assessment.",
            blocked.get_data(as_text=True),
        )

        response = reviewer.post(
            "/reviews/1/decision", data={"decision": "approve"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.query_one(
                "SELECT status FROM QuestionnaireInstance WHERE instance_id=1"
            )["status"],
            "Approved",
        )

        for bad in ("", "abc", "-1", "101", "nan"):
            reviewer.post("/reviews/1/assessment", data={"score_1": bad})
        reviewer.post("/reviews/1/assessment", data={})  # text answer left unscored
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM RiskScore")["n"], 0)
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM QuestionScore")["n"], 0)
        self.assertIn("score must be between 0 and 100", reviewer.post(
            "/reviews/1/assessment", data={"score_1": "101"}, follow_redirects=True).get_data(as_text=True))
        # The reviewer can't override the calculated total
        reviewer.post("/reviews/1/assessment", data={"score_1": "20", "score": "99"})
        self.assertEqual(self.query_one("SELECT score FROM RiskScore")["score"], 20)
        self.execute("DELETE FROM RiskScore")
        self.execute("UPDATE QuestionnaireInstance SET status='Approved' WHERE instance_id=1")
        self.assertEqual(self.client.post("/reviews/1/assessment", data={"score_1": "50"}).status_code, 403)
        admin = self.login("admin@example.test")
        self.assertEqual(admin.post("/reviews/1/assessment", data={"score_1": "50"}).status_code, 403)
        self.assertNotIn("Save Risk Score", admin.get("/reviews/1").get_data(as_text=True))
        # Can't score before review starts or after the questionnaire is closed
        self.execute("UPDATE QuestionnaireInstance SET status='Completed' WHERE instance_id=1")
        reviewer.post("/reviews/1/assessment", data={"score_1": "50"})
        self.assertEqual(self.query_one("SELECT COUNT(*) AS n FROM RiskScore")["n"], 0)


    # --- Issue #60: Record-level access control ---

    def test_submitter_cannot_access_another_assignment(self):
        self.seed_assignment("Assigned", 1)
        self.seed_assignment("Assigned", 2)

        # Two different Risk Submitters.
        self.execute(
            "INSERT INTO User "
            "(user_id,name,email,role,password_hash) "
            "VALUES (%s,%s,%s,%s,%s)",
            (5, "Other Submitter", "other@example.test",
             "Risk Submitter", PASSWORD_HASH),
        )

        self.execute(
            "UPDATE QuestionnaireInstance SET assigned_to=3 "
            "WHERE instance_id=1"
        )
        self.execute(
            "UPDATE QuestionnaireInstance SET assigned_to=5 "
            "WHERE instance_id=2"
        )

        submitter = self.login("submitter@example.test")

        # Their own assignment is accessible.
        self.assertEqual(
            submitter.get("/responses/1").status_code, 200
        )

        # Another user's assignment must be inaccessible.
        self.assertEqual(
            submitter.get("/responses/2").status_code, 403
        )
        self.assertEqual(
            submitter.post(
                "/responses/2",
                data={"action": "save", "question_1": "Unauthorized"},
            ).status_code,
            403,
        )

        # Unauthorized requests must not change saved data.
        self.assertEqual(
            self.query_one(
                "SELECT status FROM QuestionnaireInstance "
                "WHERE instance_id=2"
            )["status"],
            "Assigned",
        )
        self.assertEqual(
            self.query_one(
                "SELECT COUNT(*) AS n FROM Response "
                "WHERE instance_id=2"
            )["n"],
            0,
        )

    def test_manager_can_view_but_cannot_edit_responses(self):
        self.seed_assignment("Submitted", 1)
        manager = self.login("manager@example.test")

        self.assertEqual(
            manager.get("/responses/1").status_code, 200
        )
        self.assertEqual(
            manager.post(
                "/responses/1",
                data={"action": "save", "question_1": "Unauthorized"},
            ).status_code,
            403,
        )

        self.assertEqual(
            self.query_one(
                "SELECT COUNT(*) AS n FROM Response "
                "WHERE instance_id=1"
            )["n"],
            0,
        )


if __name__ == "__main__":
    unittest.main()
