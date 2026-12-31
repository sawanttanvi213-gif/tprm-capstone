"""Opt-in real MySQL integration check. No existing database is reset.

ISSUE53_MYSQL_TEST=1 MYSQL_HOST=127.0.0.1 MYSQL_PORT=3307 MYSQL_USER=root \
    python -m unittest discover -s tests -p test_mysql_integration.py -v

Requires CREATE/DROP DATABASE permission. Creates and drops only a unique
issue53_test_<uuid> database; uses the checked-in schema and real Flask driver.
"""
import os
from pathlib import Path
import re
import unittest
from uuid import uuid4
from datetime import date, timedelta

import MySQLdb
from flask import template_rendered
from werkzeug.security import generate_password_hash

from app import create_app
from app import db


@unittest.skipUnless(os.environ.get("ISSUE53_MYSQL_TEST") == "1", "opt-in disposable MySQL check")
class MySQLIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app("production")
        cls.app.config.update(TESTING=True)
        config = cls.app.config
        cls.admin = MySQLdb.connect(host=config["MYSQL_HOST"], port=config["MYSQL_PORT"],
                                   user=config["MYSQL_USER"], passwd=config["MYSQL_PASSWORD"])
        cls.database = "issue53_test_" + uuid4().hex
        cur = cls.admin.cursor()
        cur.execute(f"CREATE DATABASE `{cls.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        cls.addClassCleanup(cls.cleanup_database)
        cur.execute(f"USE `{cls.database}`")
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        schema = (Path(__file__).resolve().parents[1] / "database/schema.sql").read_text()
        # Execute only CREATE TABLE statements, never the dump's DROP commands.
        for statement in re.findall(r"CREATE TABLE .*?;", schema, re.S):
            cur.execute(statement)
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
        cur.close()
        config["MYSQL_DB"] = cls.database

    @classmethod
    def cleanup_database(cls):
        cur = cls.admin.cursor()
        cur.execute(f"DROP DATABASE `{cls.database}`")
        cur.close()
        cls.admin.close()

    def test_full_integration_and_regressions(self):
        def execute(sql, params=None):
            with self.app.app_context():
                return db.execute(sql, params)

        def query_one(sql, params=None):
            with self.app.app_context():
                return db.query_one(sql, params)

        def query_all(sql, params=None):
            with self.app.app_context():
                return db.query_all(sql, params)

        contexts = []

        def capture(sender, template, context, **extra):
            contexts.append(context)

        template_rendered.connect(capture, self.app, weak=False)
        self.addCleanup(template_rendered.disconnect, capture, self.app)
        password = "Integration123!"
        users = {}
        for role in ("Admin", "Risk Manager", "Risk Submitter", "Risk Reviewer"):
            users[role] = execute("INSERT INTO User (name,email,role,password_hash) VALUES (%s,%s,%s,%s)",
                                  (role, role + "@example.test", role, generate_password_hash(password)))
        clients = {}
        for role in users:
            client = self.app.test_client()
            self.assertEqual(client.post("/login", data={"email": role + "@example.test", "password": password}).status_code, 302)
            clients[role] = client
        manager, submitter, reviewer, admin = [clients[r] for r in ("Risk Manager", "Risk Submitter", "Risk Reviewer", "Admin")]
        self.assertEqual(self.app.test_client().get("/workflow/api").status_code, 401)
        for client in clients.values():
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(client.get("/workflow/").status_code, 200)
        self.assertEqual(submitter.get("/reviews/1").status_code, 403)
        self.assertEqual(reviewer.get("/questionnaires/").status_code, 403)
        self.assertEqual(manager.get("/users/").status_code, 403)
        self.assertEqual(admin.post("/questionnaires/api/templates", json={}).status_code, 403)
        payload = {"template_name": "Integration questionnaire", "description": "All four types",
                   "medium_threshold": 40, "high_threshold": 70, "sections": [
            {"section_name": "Choices", "weight": 50, "questions": [
                {"question_text": "Radio", "question_type": "radio", "required": True, "weight": 50,
                 "options": [{"option_text": "Yes", "score_value": 0}, {"option_text": "No", "score_value": 100}]},
                {"question_text": "Select", "question_type": "select", "weight": 50,
                 "options": [{"option_text": "A", "score_value": 20}, {"option_text": "B", "score_value": 80}]}]},
            {"section_name": "Text", "weight": 50, "questions": [
                {"question_text": "Text", "question_type": "text", "required": True, "weight": 100},
                {"question_text": "Textarea", "question_type": "textarea", "weight": 0}]}]}
        response = manager.post("/questionnaires/api/templates", json=payload)
        self.assertEqual(response.status_code, 201)
        tid = response.json["template_id"]
        self.assertEqual(manager.put(f"/questionnaires/api/templates/{tid}", json=payload).status_code, 200)
        template = manager.get(f"/questionnaires/api/templates/{tid}").json
        questions = [q for section in template["sections"] for q in section["questions"]]
        self.assertEqual([q["question_type"] for q in questions], ["radio", "select", "text", "textarea"])
        tp = manager.post("/third-parties/api", json={"name": "Integration vendor"}).json["third_party_id"]
        options = manager.get("/assignments/api/options").json
        self.assertIn(users["Risk Submitter"], [u["user_id"] for u in options["submitters"]])
        response = manager.post("/assignments/api", json={"template_id": tid, "third_party_id": tp,
                                 "assigned_to": users["Risk Submitter"], "due_date": str(date.today() + timedelta(days=10))})
        self.assertEqual(response.status_code, 201)
        iid = response.json["instance_id"]
        self.assertEqual(manager.put(f"/questionnaires/api/templates/{tid}", json=payload).status_code, 409)
        version = manager.post(f"/questionnaires/api/templates/{tid}/versions", json={})
        self.assertEqual(version.status_code, 201)
        copied = manager.get(f'/questionnaires/api/templates/{version.json["template_id"]}').json
        self.assertEqual(copied["version"], 2)
        self.assertEqual(len(copied["sections"]), 2)
        self.assertEqual(copied["sections"][0]["questions"][0]["options"][0]["option_text"], "Yes")
        fields = {f'question_{q["question_id"]}': str(q["options"][0]["option_id"]) if q["options"] else "Saved answer" for q in questions}
        self.assertEqual(submitter.post(f"/responses/{iid}", data={**fields, "action": "save"}).status_code, 302)
        # Clearing optional select and text values persists through a fresh GET.
        cleared = {**fields, f'question_{questions[1]["question_id"]}': "", f'question_{questions[3]["question_id"]}': ""}
        submitter.post(f"/responses/{iid}", data={**cleared, "action": "save"})
        self.assertEqual(len(query_all("SELECT * FROM Response WHERE instance_id=%s", (iid,))), 2)
        self.assertEqual(submitter.get(f"/responses/{iid}").status_code, 200)
        invalid = {**fields, f'question_{questions[0]["question_id"]}': "999999", "action": "submit"}
        self.assertIn("valid option", submitter.post(f"/responses/{iid}", data=invalid).text)
        self.assertEqual(query_one("SELECT status FROM QuestionnaireInstance WHERE instance_id=%s", (iid,))["status"], "In Progress")
        submitter.post(f"/responses/{iid}", data={**fields, "action": "submit"})
        self.assertEqual(reviewer.get(f"/reviews/{iid}").status_code, 200)
        reviewer.post(f"/reviews/{iid}", data={f'comment_{questions[0]["question_id"]}': "Review comment"})
        self.assertIn("Review comment", reviewer.get(f"/reviews/{iid}").text)
        reviewer.post(f"/reviews/{iid}/decision", data={"decision": "approve"})
        # Weighted: Radio "Yes" 0 x 25% + Select "A" 20 x 25% + Text (reviewer) x 50%
        text_id = questions[2]["question_id"]
        for score in (20, 100):
            reviewer.post(f"/reviews/{iid}/assessment",
                          data={f"score_{text_id}": str(score), "overall_notes": "Latest notes"})
        self.assertEqual(query_one("SELECT score FROM QuestionScore WHERE instance_id=%s", (iid,))["score"], 100)
        self.assertEqual(query_one("SELECT review_status FROM Review WHERE instance_id=%s", (iid,))["review_status"], "Completed")
        dashboard = manager.get("/?status=Assessed")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("Medium", dashboard.text)
        self.assertIn("Latest notes", dashboard.text)
        self.assertEqual(contexts[-1]["counts"]["Assessed"], 1)
        self.assertEqual(len(contexts[-1]["items"]), 1)
        self.assertEqual(contexts[-1]["items"][0]["score"], 55)
        self.assertEqual(contexts[-1]["items"][0]["completed_reviews"], 1)
        aid = query_one("SELECT assessment_id FROM Assessment WHERE instance_id=%s", (iid,))["assessment_id"]
        mitigation = {"action_description": "Improve controls", "owner": "Owner", "due_date": "2027-01-01", "status": "Completed"}
        reviewer.post(f"/mitigations/assessment/{aid}/create", data=mitigation)
        row = query_one("SELECT * FROM MitigationAction WHERE assessment_id=%s", (aid,))
        mid = row["mitigation_id"]
        self.assertEqual(row["due_date"], date(2027, 1, 1))
        self.assertEqual(row["status"], "Completed")
        self.assertEqual(row["completion_date"], date.today())
        execute("UPDATE MitigationAction SET completion_date='2026-01-01' WHERE mitigation_id=%s", (mid,))
        reviewer.post(f"/mitigations/{mid}/update", data={**mitigation, "owner": "Updated owner"})
        row = query_one("SELECT * FROM MitigationAction WHERE mitigation_id=%s", (mid,))
        self.assertEqual(row["completion_date"], date(2026, 1, 1))
        self.assertEqual(row["owner"], "Updated owner")
        reviewer.post(f"/mitigations/{mid}/update", data={**mitigation, "status": "In Progress"})
        self.assertIsNone(query_one("SELECT completion_date FROM MitigationAction WHERE mitigation_id=%s", (mid,))["completion_date"])
        self.assertEqual(admin.post(f"/mitigations/{mid}/update", data=mitigation).status_code, 403)
        self.assertEqual(manager.post(f"/workflow/api/{iid}/status", json={"status": "Completed"}).status_code, 200)
        schedule = query_one("SELECT * FROM Reassessment WHERE third_party_id=%s", (tp,))
        rid = schedule["reassessment_id"]
        from app.reassessment import next_date_for_tier
        self.assertEqual(schedule["scheduled_date"], next_date_for_tier("Medium"))
        manager.post(f"/reassessments/{rid}/reschedule", data={"scheduled_date": str(date.today() - timedelta(days=1))})
        self.assertIn("Overdue by 1 day", manager.get("/reassessments/").text)
        self.assertIn("Reassessment reminder", manager.get("/").text)
        manager.post(f"/reassessments/{rid}/reschedule", data={"scheduled_date": str(date.today() + timedelta(days=5))})
        self.assertIn("Due in 5 days", manager.get("/reassessments/").text)
        manager.post(f"/reassessments/{rid}/cancel")
        self.assertEqual(query_one("SELECT status FROM Reassessment WHERE reassessment_id=%s", (rid,))["status"], "Cancelled")
        self.assertEqual(manager.get("/assignments/api").status_code, 200)
        self.assertEqual(manager.get("/workflow/api").status_code, 200)
