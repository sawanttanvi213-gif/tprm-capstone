#!/usr/bin/env bash
# Reset tprm_db to the starting state for the mid-point demo.
#
# WARNING: erases everything in tprm_db, then rebuilds it from
# database/schema.sql + database/sample_data.sql and adds demo records
# through the app itself (so every row passes the app's own validation).
#
# Run from the repo root:   ./scripts/reset_demo.sh
#
# Starting state after a reset:
#   Third parties: ABC Manufacturing, XYZ Logistics, Northwind Components
#   Template "Manufacturer Risk Assessment" (6 questions, weighted risk scoring,
#            tiers Medium from 40 / High from 70, locked once assigned)
#   #1 XYZ Logistics      Jordan Smith  Completed  score 15.2 (Low), 1 mitigation action,
#                                                  reassessment due in 24 months
#   #2 XYZ Logistics      Maya Lee      In Progress
#   #3 ABC Manufacturing  Jordan Smith  Submitted   <- fallback for use case 3
#   Northwind has no questionnaire yet; the demo assigns it live.
#   Users: the six accounts in sample_data.sql, including two Risk Reviewers.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then echo "No .env file found. Copy .env.example to .env first."; exit 1; fi
set -a; source .env; set +a
export MYSQL_PWD="$MYSQL_PASSWORD"
MYSQL="$(command -v mysql || echo /usr/local/mysql/bin/mysql)"
PYTHON="venv/bin/python"; [ -x "$PYTHON" ] || PYTHON=python

read -r -p "This erases all data in $MYSQL_DB. Continue? [y/N] " answer
[ "$answer" = "y" ] || [ "$answer" = "Y" ] || { echo "Cancelled."; exit 0; }

echo "Rebuilding $MYSQL_DB..."
"$MYSQL" -h"$MYSQL_HOST" -P"$MYSQL_PORT" -u"$MYSQL_USER" "$MYSQL_DB" < database/schema.sql
"$MYSQL" -h"$MYSQL_HOST" -P"$MYSQL_PORT" -u"$MYSQL_USER" "$MYSQL_DB" < database/sample_data.sql

echo "Adding demo records..."
"$PYTHON" - <<'EOF'
import re
from app import create_app

app = create_app("development")


def login(email):
    client = app.test_client()
    response = client.post("/login", data={"email": email, "password": "Password123!"})
    assert response.status_code == 302, f"Could not log in as {email}"
    return client


def ok(response, what):
    assert response.status_code < 400, f"{what} failed: {response.status_code} {response.get_data(as_text=True)[:200]}"
    return response


manager = login("manager@example.com")
jordan = login("jsmith@example.com")
maya = login("mlee@example.com")
reviewer = login("dcohen@example.com")

ok(manager.post("/third-parties/api", json={
    "name": "Northwind Components", "category": "External Manufacturer",
    "contact_information": "quality@northwind.example"}), "Add Northwind")

def opts(*pairs):
    """(answer, risk value 0-100) pairs -> builder options"""
    return [{"option_text": text, "score_value": value} for text, value in pairs]


# Weighted risk scoring: sections add up to 100%, questions add up to 100% of
# their section. Choice answers carry a risk value; the reviewer scores text.
template_id = ok(manager.post("/questionnaires/api/templates", json={
    "template_name": "Manufacturer Risk Assessment",
    "description": "Quality, security, and continuity review for external manufacturers",
    "medium_threshold": 40, "high_threshold": 70,
    "sections": [
        {"section_name": "Quality & Compliance", "description": "Manufacturing quality controls", "weight": 40, "questions": [
            {"question_text": "Is the facility ISO 9001 certified?", "question_type": "radio", "weight": 40,
             "required": True, "options": opts(("Yes", 0), ("No", 100), ("In progress", 50))},
            {"question_text": "When was the last regulatory inspection?", "question_type": "select", "weight": 40,
             "required": True, "options": opts(("Within 12 months", 0), ("1-3 years ago", 40),
                                                ("Over 3 years ago", 80), ("Never", 100))},
            {"question_text": "Describe any open corrective actions.", "question_type": "textarea", "weight": 20,
             "required": False}]},
        {"section_name": "Information Security", "description": "", "weight": 40, "questions": [
            {"question_text": "Is MFA enforced for remote access to production systems?", "question_type": "radio",
             "weight": 100, "required": True, "options": opts(("Yes", 0), ("No", 100))},
            {"question_text": "Name of the security contact", "question_type": "text", "weight": 0, "required": True}]},
        {"section_name": "Business Continuity", "description": "", "weight": 20, "questions": [
            {"question_text": "Describe the disaster recovery plan and last test date.",
             "question_type": "textarea", "weight": 100, "required": True}]},
    ]}), "Create template").get_json()["template_id"]

options = manager.get("/assignments/api/options").get_json()
submitters = {u["email"]: u["user_id"] for u in options["submitters"]}
third_parties = {t["name"]: t["third_party_id"] for t in options["third_parties"]}


def assign(vendor, email, due):
    return ok(manager.post("/assignments/api", json={
        "template_id": template_id, "third_party_id": third_parties[vendor],
        "assigned_to": submitters[email], "due_date": due}), f"Assign {vendor}").get_json()["instance_id"]


def answer(client, instance_id, action):
    """Fill every question: first option for choice questions, text otherwise."""
    page = client.get(f"/responses/{instance_id}").get_data(as_text=True)
    data = {"action": action}
    for name in dict.fromkeys(re.findall(r'name="(question_\d+)"', page)):
        options = re.findall(rf'name="{name}"[^>]*value="(\d+)"|value="(\d+)"[^>]*name="{name}"', page)
        select = re.search(rf'<select[^>]*name="{name}"[^>]*>(.*?)</select>', page, re.S)
        if select:
            data[name] = re.findall(r'value="(\d+)"', select.group(1))[0]
        elif options:
            data[name] = next(a or b for a, b in options)
        else:
            data[name] = "Documented and reviewed annually; last tested March 2026."
    ok(client.post(f"/responses/{instance_id}", data=data), f"{action} #{instance_id}")


from datetime import date, timedelta
soon = (date.today() + timedelta(days=10)).isoformat()
later = (date.today() + timedelta(days=14)).isoformat()

done = assign("XYZ Logistics", "jsmith@example.com", soon)
answer(jordan, done, "submit")
reviewer.get(f"/reviews/{done}")
# Issue #55: the reviewer approves the submission before scoring it
ok(reviewer.post(f"/reviews/{done}/decision", data={"decision": "approve"}), "Approve #1")
# Choice answers score themselves; the reviewer scores the two weighted text answers:
# corrective actions 40 x 8% + DR plan 60 x 20% = 15.2 (Low)
review_page = reviewer.get(f"/reviews/{done}").get_data(as_text=True)
text_scores = dict(zip(re.findall(r'name="(score_\d+)"', review_page), ("40", "60")))
assert len(text_scores) == 2, f"Expected 2 text answers to score, found {len(text_scores)}"
ok(reviewer.post(f"/reviews/{done}/assessment", data={
    **text_scores, "overall_notes": "Strong controls; minor documentation gaps."}), "Score #1")
status = {i["instance_id"]: i["status"] for i in manager.get("/workflow/api").get_json()["items"]}[done]
assert status == "Assessed", f"Score #1 was not saved (status is {status})"
# One mitigation action on #1's assessment, so the demo shows mitigation tracking
assessment_id = re.search(r'/mitigations/assessment/(\d+)/create', reviewer.get(f"/reviews/{done}").get_data(as_text=True)).group(1)
ok(reviewer.post(f"/mitigations/assessment/{assessment_id}/create", data={
    "action_description": "Send updated quality manual and inspection records",
    "owner": "XYZ Logistics", "due_date": later, "status": "In Progress"}), "Mitigation for #1")
ok(manager.post(f"/workflow/api/{done}/status", json={"status": "Completed"}), "Complete #1")

in_progress = assign("XYZ Logistics", "mlee@example.com", later)
answer(maya, in_progress, "save")

submitted = assign("ABC Manufacturing", "jsmith@example.com", later)
answer(jordan, submitted, "submit")

assert (done, in_progress, submitted) == (1, 2, 3), (done, in_progress, submitted)
for item in manager.get("/workflow/api").get_json()["items"][::-1]:
    print(f"  #{item['instance_id']} {item['third_party_name']:<22} {item['assigned_to_name']:<14} {item['status']}")
EOF

echo "Done. Demo accounts all use the password Password123!"
