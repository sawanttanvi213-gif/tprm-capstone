# TPRM System — Third-Party Risk Management (Capstone)

A proof-of-concept Third-Party Risk Management system. The client assesses its third parties internally: a Risk Manager builds a questionnaire and assigns it to a Risk Submitter for a given third party, the submitter completes it, a Risk Reviewer either sends it back for corrections or approves it and records a risk score and any mitigation actions, and the Risk Manager closes it. Closing it schedules the third party's next reassessment.

Third parties do not log in. Every user is internal to the client.

**Stack:** Python · Flask · Flask-Login · MySQL (`flask-mysqldb`) · Bootstrap 5 · jQuery

---

## About this copy

This was a team capstone for BUDT 748 Industry Practicum at the University of Maryland, Fall 2026. Our client was Dov Gardin at Apotex.

**Team:** Rishika Methi, Ryan Jaikeran, Rohith Tappa, Dhvani Khatri and Tanvi Sawant.

This is Tanvi Sawant's portfolio copy of the team's code. The team's commit history is not included. It is a student proof of concept, not a system in use at Apotex. The vendors, users and scores in it are sample data.

![Risk assessment in the interactive prototype, showing a score of 82, High risk](docs/images/apotex-score.webp)

Added to this copy:

- `prototype/` is an interactive prototype of the workflow, built later with Claude, an AI assistant. Open `prototype/index.html` in a browser. It runs on sample data and does not connect to the Flask application or MySQL.
- `docs/images/` holds screenshots of that prototype.
- `docs/testing/qa-summary.md` has the final results: 62 tests discovered, 61 passed, 1 skipped, 0 failed, plus the completed manual testing. `docs/testing/test-results.txt` is the log of an older 33-test run.

---

## User Roles

Every page except `/login` and `/api/health` requires a login. Each user has one role. Full permissions are in [docs/user-roles.md](docs/user-roles.md).

| Role | What they do | Pages |
|---|---|---|
| **Admin** | Adds and removes users. Can view every page, but only changes data on the Users page. | All (read-only), Users |
| **Risk Manager** | Builds questionnaire templates, manages third parties, assigns questionnaires, monitors progress, closes assessed questionnaires, and manages reassessments. Can read submitted responses but not the review page. | Dashboard, Third Parties, Questionnaires, Assignments, Reassessments, Workflow |
| **Risk Submitter** | Completes and submits the questionnaires assigned to them, and corrects and resubmits any that are sent back. Sees only their own questionnaires. | Dashboard, Workflow, their assigned questionnaires |
| **Risk Reviewer** | Reviews submitted questionnaires, comments on answers, sends back or approves, records the risk score, and tracks mitigation actions. Sees questionnaires from Submitted onward. | Dashboard, Workflow, Review page (opened from Workflow or Dashboard) |

**Approval** is done by the Risk Reviewer on the review page (**Approve Questionnaire**) and is required before a risk score can be saved. The original design, where the Risk Manager picks a separate approver for each questionnaire and that approver closes it, is **not built**. Today the Risk Manager closes every questionnaire (see [Next Steps](#next-steps)).

### Questionnaire workflow

```
Assigned → In Progress → Submitted → Under Review → Approved → Assessed → Completed
                             ↑             │
                             └─ Returned ←─┘
```

| Status | Set by | How |
|---|---|---|
| Assigned | Risk Manager | Assigns a questionnaire on the Assignments page |
| In Progress | Risk Submitter | Clicks **Save Draft** |
| Submitted | Risk Submitter | Clicks **Submit** (or resubmits after a send-back) |
| Under Review | Risk Reviewer | Opens the submitted questionnaire |
| Returned | Risk Reviewer | **Send Back for Corrections** with a required reason. The submitter sees the reason, edits, and resubmits. |
| Approved | Risk Reviewer | **Approve Questionnaire** |
| Assessed | Risk Reviewer | Saves a risk score. Mitigation actions can then be added. |
| Completed | Risk Manager | **Mark Completed** on the Workflow page. This schedules the next reassessment. |

Steps can't be skipped. Status rules live in [app/workflow.py](app/workflow.py), and the full process is in [docs/workflow.md](docs/workflow.md).

---

## Current Status

| Area | Status |
|---|---|
| Database schema (`tprm_db`, 15 tables) | Done |
| Login, logout, and role-based access | Done |
| User management (Admin adds / removes users) | Done |
| Third parties: add, list, delete | Done |
| Questionnaire builder: sections, questions, options, versions | Done |
| Questionnaire assignment to a Risk Submitter | Done |
| Questionnaire response: save draft, submit, resubmit after send-back | Done |
| Reviewer comments on individual answers | Done |
| Send back for corrections and reviewer approval (`Returned`, `Approved`) | Done |
| Weighted risk scoring and tiers | Done: weights, answer risk values, and tier thresholds set per template in the builder; reviewer scores text answers |
| Mitigation actions: add and update on the review page | Done |
| Reassessment scheduling, reminders, and alerts | Done: scheduled when a questionnaire is Completed; **placeholder** frequency by tier |
| Workflow tracking page | Done |
| Dashboard | Done: workflow, review progress, risk tiers, and upcoming / overdue reassessments, scoped by role |
| Automated tests | 62 tests ([Running the Tests](#running-the-tests)) |
| Separate approver per questionnaire who closes the assessment | Not built; the Risk Manager closes questionnaires |
| Email notifications | Not built; alerts are in-app only |

---

## Install and Setup

### Prerequisites

- Python 3.10+
- MySQL Server 8 (MySQL Workbench is optional but handy)
- **Mac only:** Homebrew `pkg-config`, which is needed to build the MySQL driver:
  ```bash
  brew install pkg-config
  ```
  If you installed MySQL from the mysql.com installer rather than Homebrew, also put its tools on your PATH before installing dependencies:
  ```bash
  export PATH="/usr/local/mysql/bin:$PATH"
  ```

### 1. Clone the repo

```bash
git clone https://github.com/UMDMSISCapstone/trpm-capstone.git
cd trpm-capstone
```

### 2. Create the database

In MySQL Workbench (or the `mysql` command line), run:

```sql
CREATE DATABASE tprm_db;
USE tprm_db;
```

Then run these two files, in order (Workbench: File → Open SQL Script → Execute):

1. `database/schema.sql` creates the tables.
2. `database/sample_data.sql` adds demo users, third parties, and templates.

> **Warning:** `schema.sql` begins each table with `DROP TABLE IF EXISTS`. Re-running it **erases all data** in `tprm_db`.

**Already have a `tprm_db`?** Don't re-run `schema.sql`. Instead, run whichever migrations you haven't run yet, once each and in order:

- `database/migrations/001_user_logins.sql` (if your database is from before logins were added): adds the `password_hash` column and renames the old roles. Then run `sample_data.sql` for the demo logins.
- `database/migrations/002_weighted_risk_scoring.sql` (if your database is from before weighted risk scoring): adds the tier thresholds, section weights, and the `QuestionScore` table. The app shows errors on the builder and review pages until this has run. Templates made before it have no weights, so they can't be assigned until you create a new version and weight it. Running `./scripts/reset_demo.sh` instead rebuilds everything with a weighted demo template.

### 3. Create a virtual environment

```bash
python3 -m venv venv

source venv/bin/activate          # Mac / Linux
.\venv\Scripts\activate           # Windows
```

On Windows, if PowerShell blocks the activate script, run:
```powershell
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
```

> **Using Anaconda?** Conda's `python` and `pip` can shadow the venv's, so packages install somewhere the app can't see. After activating, check that `which python` and `which pip` both point inside `venv/`. If they don't, create the venv with a non-conda Python, for example `/opt/homebrew/bin/python3 -m venv venv` on Mac.

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure your environment

Copy the example file, then set your own MySQL password in it:

```bash
cp .env.example .env              # Mac / Linux
copy .env.example .env            # Windows
```

| Variable | Default | Purpose |
|---|---|---|
| `FLASK_ENV` | `development` | `development` turns on debug mode and auto-reload |
| `SECRET_KEY` | dev placeholder | Signs login session cookies. Use a random string. |
| `MYSQL_HOST` | `localhost` | |
| `MYSQL_PORT` | `3306` | |
| `MYSQL_USER` | `root` | |
| `MYSQL_PASSWORD` | *(empty)* | **Set this to your MySQL password** |
| `MYSQL_DB` | `tprm_db` | |

`.env` is git-ignored, so your password is never committed. Save the file before running the app.

### 6. Run the app

```bash
python run.py
```

Open **http://127.0.0.1:5000/**. You'll be sent to the login page.

To confirm the database connection, visit **http://127.0.0.1:5000/api/health**. It should return:
```json
{ "status": "ok", "database": "connected" }
```

### 7. Log in

`sample_data.sql` creates these demo accounts (at least one per role). They all use the password **`Password123!`**:

| Email | Role |
|---|---|
| `admin@example.com` | Admin |
| `manager@example.com` | Risk Manager |
| `jsmith@example.com` | Risk Submitter |
| `mlee@example.com` | Risk Submitter |
| `dcohen@example.com` | Risk Reviewer |
| `sam.patel@example.com` | Risk Reviewer |

To start without sample data, create your own Admin, log in, and add other users from the **Users** page:

```bash
flask --app run create-admin
```

### Demo data

To load a ready-made demo state, run (Mac / Linux, or Git Bash on Windows):

```bash
./scripts/reset_demo.sh
```

It needs `tprm_db` to exist (step 2) and a saved `.env` (step 5). Afterwards the database holds:

| # | Third party | Submitter | Status |
|---|---|---|---|
| 1 | XYZ Logistics | Jordan Smith | Completed: score 32 (Low), one mitigation action, reassessment due in 24 months |
| 2 | XYZ Logistics | Maya Lee | In Progress |
| 3 | ABC Manufacturing | Jordan Smith | Submitted, ready to review live |

It also adds Northwind Components (no questionnaire yet, so it can be assigned live) and a six-question Manufacturer Risk Assessment template.

> **Warning:** this erases everything in `tprm_db` before rebuilding it. It asks for confirmation first.

### Try the full flow

1. **Assign:** log in as **manager@example.com**. Build a questionnaire under **Questionnaires** (or use the demo template). Set the risk tiers, give each section and question a weight (**Split ... Weights Evenly** fills them in), and give each answer option a risk value. Then assign it to Jordan Smith under **Assignments**.
2. **Respond:** log in as **jsmith@example.com**. On **Workflow**, click **Open Questionnaire**, answer it, and click **Submit Questionnaire**.
3. **Review:** log in as **dcohen@example.com**. On **Workflow**, click **Start Review** and add comments on answers.
4. **Send back (optional):** type a reason and click **Send Back for Corrections**. Jordan sees the reason, fixes the answers, and clicks **Resubmit Questionnaire**. The reviewer opens it again.
5. **Approve and score:** click **Approve Questionnaire**. The Risk Assessment table scores choice answers automatically. Enter a 0-100 score for each text answer, then click **Save Risk Score and Mark Assessed**.
6. **Mitigation:** still on the review page, click **Add Mitigation Action** (description, owner, due date, status). Use **Update Action** to change its status later.
7. **Close:** log back in as the manager. The dashboard shows the score and tier. Click **Mark Completed** on the **Workflow** page.
8. **Reassessment:** open **Reassessments**. The third party is now scheduled for reassessment based on its tier. To show the alerts, click **Reschedule** and pick a past date: the row turns red, the navbar shows a badge, and the dashboard shows a reminder. **Start Reassessment** opens Assignments with that third party selected.

### Running the tests

The tests use a temporary SQLite database, so they don't need MySQL and never touch `tprm_db`:

```bash
python -m unittest discover -s tests -v
```

They cover role access, every workflow transition (including send-back and approval), risk scoring, mitigation actions, reassessment scheduling and alerts, and the dashboard. What was checked by hand against MySQL is in [docs/testing.md](docs/testing.md).

---

## Pages and API Endpoints

| Method | URL | Who | Description |
|---|---|---|---|
| GET, POST | `/login` | Anyone | Log in with email and password |
| POST | `/logout` | Logged in | Log out |
| GET | `/api/health` | Anyone | App and database health check |
| GET | `/` | All roles | Dashboard |
| GET | `/users/` | Admin | User management page |
| GET | `/users/api` | Admin | List users (JSON) |
| POST | `/users/api` | Admin | Add a user: `{ name, email, role, password }` |
| POST | `/users/api/<id>/status` | Admin | Remove or restore a user: `{ status: "Inactive" \| "Active" }` |
| GET | `/third-parties/` | Manager | Third parties page |
| GET | `/third-parties/api` | Manager | List third parties (JSON) |
| POST | `/third-parties/api` | Manager | Add a third party: `{ name, category, contact_information }` |
| DELETE | `/third-parties/api/<id>` | Manager | Delete a third party |
| GET | `/questionnaires/` | Manager | Questionnaire templates page |
| GET | `/questionnaires/builder` | Manager | Builder for a new template |
| GET | `/questionnaires/<id>/builder` | Manager | Builder for an existing template (read-only once assigned) |
| GET | `/questionnaires/api/templates` | Manager | List templates (JSON) |
| GET | `/questionnaires/api/templates/<id>` | Manager | One template with its sections, questions, and options (JSON) |
| POST | `/questionnaires/api/templates` | Manager | Add a template: `{ template_name, description, medium_threshold, high_threshold, sections }`. Each section has a `weight` and `questions`; each question has a `weight` and `options` of `{ option_text, score_value }`. Rejected unless the weights add up (see [docs/workflow.md](docs/workflow.md#6-score-the-risk-risk-reviewer--assessed)). |
| PUT | `/questionnaires/api/templates/<id>` | Manager | Replace a template's details and sections. Returns 409 once assigned. |
| POST | `/questionnaires/api/templates/<id>/versions` | Manager | Copy a template into a new editable Draft version |
| DELETE | `/questionnaires/api/templates/<id>` | Manager | Delete a template. Returns 409 once assigned. |
| GET | `/assignments/` | Manager | Assignments page |
| GET | `/assignments/api/options` | Manager | Templates (only those with risk scoring set up), third parties, and submitters for the assignment form (JSON) |
| GET | `/assignments/api` | Manager | List questionnaire instances (JSON) |
| POST | `/assignments/api` | Manager | Assign: `{ template_id, third_party_id, assigned_to, due_date }` |
| DELETE | `/assignments/api/<id>` | Manager | Cancel an assignment that hasn't been started |
| GET, POST | `/responses/<id>` | Assigned submitter (Manager: read-only) | View, save, submit, and resubmit a questionnaire |
| GET, POST | `/reviews/<id>` | Reviewer | Review a submitted questionnaire and save comments. Opening a Submitted questionnaire moves it to Under Review. |
| POST | `/reviews/<id>/decision` | Reviewer | `decision=approve`, or `decision=send_back` with a required `decision_reason` |
| POST | `/reviews/<id>/assessment` | Reviewer | Calculate and save the weighted risk score. Send `score_<question_id>` (0-100) for each answered, weighted text question, plus optional `overall_notes`. Only after approval; moves to Assessed. |
| POST | `/mitigations/assessment/<assessment_id>/create` | Reviewer | Add a mitigation action (`action_description`, `owner`, `due_date`, `status`) |
| POST | `/mitigations/<id>/update` | Reviewer | Update a mitigation action. Status `Completed` records today as the completion date. |
| GET | `/workflow/` | All roles | Workflow tracking page |
| GET | `/workflow/api` | All roles | Questionnaires with their stage (JSON). Submitters see only their own; reviewers see Submitted onward. |
| POST | `/workflow/api/<id>/status` | Manager | Move from Assessed to Completed: `{ status: "Completed" }`. Schedules the next reassessment. |
| GET | `/reassessments/` | Manager | Upcoming and overdue reassessments |
| POST | `/reassessments/<id>/reschedule` | Manager | Change the due date (`scheduled_date`) |
| POST | `/reassessments/<id>/cancel` | Manager | Cancel a scheduled reassessment |

Admin can also use every `GET` above. Requests without a login get a redirect to `/login` (pages) or a 401 (API). The wrong role gets a 403.

POST and PUT endpoints expect `Content-Type: application/json`, except `/login`, `/responses/...`, `/reviews/...`, `/mitigations/...`, and `/reassessments/...`, which are regular HTML forms. The shared `postJSON()` and `putJSON()` helpers in `main.js` set the header for you.

<details>
<summary>Template payload used by the builder</summary>

Sections, questions, and options are saved in list order:

```json
{
  "template_name": "External Manufacturer Assessment",
  "description": "Quality and compliance questions for manufacturers",
  "sections": [
    {
      "section_name": "Quality & Compliance",
      "description": "",
      "questions": [
        { "question_text": "Does the third party meet GMP requirements?", "question_type": "radio",
          "required": true, "options": ["Yes", "No", "Not Applicable"] },
        { "question_text": "Describe any compliance concerns.", "question_type": "textarea", "required": false }
      ]
    }
  ]
}
```

`question_type` is one of `radio` (single choice), `select` (dropdown), `text` (short text), or `textarea` (long text). `radio` and `select` need at least one option.

Once a template has been assigned, its questions are locked, because responses and review comments point to specific question and option rows. To change it, use **Create New Version** in the builder.

</details>

---

## Next Steps

### 1. Decisions needed from the client

These features work today with **placeholder** rules, clearly marked in the code, so they can be swapped without restructuring:

- **Risk scoring defaults.** Weights, answer risk values, and tier thresholds are now set per template by the Risk Manager ([app/risk.py](app/risk.py)). Two rules still need confirming with the client: a weighted question left unanswered counts as 100 (highest risk), and the reviewer can't override the calculated score. The builder pre-fills Medium from 40 and High from 70 for new templates.
- **Reassessment frequency.** [app/reassessment.py](app/reassessment.py) uses High every 6 months, Medium 12, Low 24, with reminders 30 days before the due date. Replace `INTERVAL_MONTHS` and `DUE_SOON_DAYS`.
- **Who closes an assessment.** The original design had a separate approver chosen for each questionnaire. Today the reviewer approves the submission and the Risk Manager closes it. Confirm whether that is enough.
- **Mitigation sign-off.** Mitigation actions are added and closed by reviewers with no separate approval. Confirm whether the client needs one.
- **Notifications.** Alerts are in-app only. Confirm whether email is required.

### 2. Known gaps

- **Risk Managers can't see mitigation actions.** They are shown only on the review page, which is limited to Risk Reviewers. A read-only list for managers would help them track follow-up.
- **No CSRF protection** on forms and API calls (for example Flask-WTF).
- **No password change or reset.** Users can't change their own password, and Admin can't reset one.
- **Deleting a third party that has questionnaires** is correctly blocked by the database, but the page shows a generic error instead of explaining why.
- **"Overdue" means different things on two pages.** The Dashboard flags it only while a questionnaire is waiting on the submitter; the Workflow page flags anything past due that isn't Completed.

## File Structure

```
trpm-capstone/
├── run.py                      # Entry point: python run.py
├── config.py                   # Flask + MySQL settings, read from .env
├── requirements.txt            # Python dependencies
├── .env.example                # Template for your local .env
│
├── app/
│   ├── __init__.py             # create_app(): config, MySQL, login, blueprints, create-admin command
│   ├── auth.py                 # Roles, Flask-Login setup, roles_required / restrict_blueprint
│   ├── workflow.py             # Questionnaire statuses and allowed transitions
│   ├── risk.py                 # Weighted risk scoring: template rules, breakdown, tiers
│   ├── reassessment.py         # Reassessment scheduling by risk tier, reminders and alerts
│   ├── extensions.py           # Shared MySQL object
│   ├── db.py                   # query_all / query_one / execute / transaction helpers
│   │
│   ├── routes/                 # One blueprint per feature area
│   │   ├── auth.py             #   /login, /logout
│   │   ├── users.py            #   /users             User management (Admin)
│   │   ├── main.py             #   /                  Dashboard
│   │   ├── third_parties.py    #   /third-parties
│   │   ├── questionnaires.py   #   /questionnaires    Templates + builder
│   │   ├── assignments.py      #   /assignments
│   │   ├── responses.py        #   /responses         Submitter fills in a questionnaire
│   │   ├── reviews.py          #   /reviews           Review, send back / approve, risk score
│   │   ├── mitigations.py      #   /mitigations       Mitigation actions (forms on the review page)
│   │   ├── workflow.py         #   /workflow          Workflow tracking
│   │   ├── reassessments.py    #   /reassessments     Upcoming / overdue reassessments (Risk Manager)
│   │   └── api.py              #   /api/health
│   │
│   ├── templates/              # Jinja templates (base.html holds the navbar and layout)
│   └── static/                 # styles.css, main.js helpers
│
├── database/
│   ├── schema.sql              # Full schema for a fresh tprm_db
│   ├── sample_data.sql         # Demo users, third parties, templates
│   └── migrations/             # Changes for existing databases, run in order
│
├── scripts/
│   └── reset_demo.sh           # Rebuild tprm_db with the demo data
│
├── tests/                      # Automated tests (SQLite, no MySQL needed)
│
├── docs/                       # Requirements, workflow, user roles, testing, database design, ERD
└── wireframes/                 # Static HTML mockups
```

---

## Adding a New Feature

1. **Route:** create `app/routes/<feature>.py` with a `Blueprint`, restrict it to the right roles, and use the helpers in `app/db.py`:
   ```python
   from flask import Blueprint, render_template
   from app.auth import RISK_MANAGER, restrict_blueprint
   from app.db import query_all

   reports_bp = Blueprint("reports", __name__)
   restrict_blueprint(reports_bp, RISK_MANAGER)

   @reports_bp.route("/")
   def list_reports():
       rows = query_all("SELECT * FROM ThirdParty")
       return render_template("reports/list.html", rows=rows)
   ```
   Use `@roles_required(...)` instead to protect a single route. Admin can always view (GET) a protected page. Use `current_user.id` for the logged-in user.
2. **Register it** in `app/__init__.py`:
   ```python
   from app.routes.reports import reports_bp
   app.register_blueprint(reports_bp, url_prefix="/reports")
   ```
3. **Template:** add `app/templates/<feature>/list.html`, starting with `{% extends "base.html" %}`.
4. **Navbar:** add a link in `app/templates/base.html` inside the right role check, e.g. `{% if current_user.has_role(auth.RISK_MANAGER) %}`.
5. **Schema changes:** update `database/schema.sql` and add a numbered file in `database/migrations/` so teammates can update existing databases.
6. **Tests:** add `tests/test_<feature>.py`. The existing test files show how to reuse the shared test setup.

Rows come back as dictionaries (e.g. `row["name"]`) because `config.py` sets `MYSQL_CURSORCLASS = "DictCursor"`.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'flask'` or `'flask_login'` | Activate the venv, then `pip install -r requirements.txt`. With Anaconda, check that `which python` and `which pip` point inside `venv/`. |
| `pip install` fails on `mysqlclient` (Mac) | `brew install pkg-config`. With the mysql.com installer, also `export PATH="/usr/local/mysql/bin:$PATH"`, then retry. |
| Dashboard or health check shows the database isn't connected | Check that `.env` is saved, `MYSQL_PASSWORD` is right, MySQL is running, and `tprm_db` exists |
| `Access denied for user 'root'` | Wrong password in `.env` |
| `Unknown database 'tprm_db'` (app or `reset_demo.sh`) | Do step 2. `reset_demo.sh` rebuilds the tables but doesn't create the database. |
| "Approve the questionnaire before completing the risk assessment" | Expected. The reviewer must click **Approve Questionnaire** before saving a score. |
| Risk Manager gets 403 on a review page | Expected. Review pages are for Risk Reviewers; managers see status and scores on the Dashboard and Workflow pages. |
| `Unknown column 'password_hash'` | Your database predates logins. Run `database/migrations/001_user_logins.sql`. |
| "Invalid email or password" for a demo account | Run `database/sample_data.sql` to (re)set the demo accounts |
| 403 "Your role doesn't have access" | Expected. Log in as a user with the right role (see [User Roles](#user-roles)). |
| Deleting a third party or template shows an error | Questionnaire instances still reference it, so the database blocks the delete to protect that data |

---

## Documentation

- [Requirements](docs/requirements.md)
- [Workflow](docs/workflow.md)
- [User Roles](docs/user-roles.md)
- [Testing and Validation](docs/testing.md)
- [Dashboard](docs/dashboard.md)
- [Database Design](docs/database-design.md)
- [ERD](docs/erd.md)
