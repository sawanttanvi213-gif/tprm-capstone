# User Roles and Permissions

This document describes the four roles **as implemented** in the application. All users are internal to the client organization. Third parties do not log in; the client assesses each third party internally.

Every user has exactly one role. Every page except `/login` and `/api/health` requires a login. A user who opens a page their role can't use gets a **403 "Your role doesn't have access"** page.

Access rules live in [app/auth.py](../app/auth.py) (`restrict_blueprint`, `roles_required`) and in each route file under [app/routes/](../app/routes/).

---

## At a Glance

| | Admin | Risk Manager | Risk Submitter | Risk Reviewer |
|---|:---:|:---:|:---:|:---:|
| Add / remove users | ✔ | | | |
| Add / delete third parties | view | ✔ | | |
| Build questionnaire templates | view | ✔ | | |
| Assign questionnaires | view | ✔ | | |
| Answer, save, and submit a questionnaire | | | ✔ own only | |
| Correct and resubmit a returned questionnaire | | | ✔ own only | |
| Read submitted responses | view | ✔ read-only | ✔ own only | ✔ on review page |
| Comment on answers | | | | ✔ |
| Send back for corrections / approve | | | | ✔ |
| Record risk score and tier | | | | ✔ |
| Add / update mitigation actions | | | | ✔ |
| See risk scores and tiers | ✔ | ✔ | | ✔ |
| Mark a questionnaire Completed | | ✔ | | |
| Manage reassessments (reschedule, cancel, start) | view | ✔ | | |
| Reassessment alerts (navbar badge, dashboard banner) | ✔ | ✔ | | |
| Workflow page | ✔ all | ✔ all | ✔ own only | ✔ Submitted onward |
| Dashboard | ✔ all | ✔ all | ✔ own only | ✔ Submitted onward |

**view** = Admin can open the page and see everything on it, but can't change anything.

---

## 1. Admin

Manages who can use the system, and can look at everything.

**Navbar:** Dashboard, Third Parties, Questionnaires, Assignments, Reassessments, Workflow, Users

**Can:**
- Add users (name, email, role, password) on the **Users** page
- Remove a user (set Inactive) or restore one (set Active)
- Open every page in the application, including review pages, and see all data
- See reassessment alerts (navbar badge and dashboard banner)

**Can't:** change anything outside the Users page. Admin can view (GET) any page, but every save, submit, or delete returns 403. On the Reassessments page, for example, Admin sees the list without the action buttons.

To create the first Admin when not using the sample data: `flask --app run create-admin`.

---

## 2. Risk Manager

Runs the assessment process: sets up questionnaires, sends them out, tracks progress, and closes assessments.

**Navbar:** Dashboard, Third Parties, Questionnaires, Assignments, Reassessments (with an alert badge), Workflow

**Can:**
- **Third Parties:** add and delete third parties. A third party with questionnaires can't be deleted.
- **Questionnaires:** build templates with sections, questions (radio, dropdown, short text, long text), and options; set the risk scoring rules (section and question weights that add up to 100%, a 0-100 risk value per answer option, and the Medium and High tier thresholds); edit them until first assigned; create a new version of a locked template; delete an unassigned template.
- **Assignments:** assign a template to a Risk Submitter for a third party with an optional due date (only templates with risk scoring set up can be assigned); cancel an assignment that hasn't been started.
- **Responses:** open any questionnaire's answers **read-only**.
- **Workflow:** follow every questionnaire through its statuses and click **Mark Completed** once it's Assessed. Completing schedules the third party's next reassessment.
- **Reassessments:** see upcoming and overdue reassessments; **Start Reassessment** (opens Assignments with the third party selected), **Reschedule**, or **Cancel**.
- **Dashboard:** see all questionnaires with status counts, review progress, risk scores and tiers, and reassessment reminders.

**Can't:** open review pages, comment, approve, score, or manage mitigation actions. These belong to the Risk Reviewer. Because mitigation actions appear only on the review page, **a Risk Manager can't currently see them** (see the README's Known Gaps).

---

## 3. Risk Submitter

Completes questionnaires about the third party being assessed.

**Navbar:** Dashboard, Workflow

**Can:**
- See **only the questionnaires assigned to them**, on the Dashboard and Workflow pages
- Open a questionnaire, answer it, and **Save Draft** (status becomes In Progress)
- **Submit Questionnaire** once every required question is answered (status becomes Submitted)
- When a reviewer sends it back: see the reviewer's reason at the top of the questionnaire, edit the answers, and **Resubmit Questionnaire**

**Can't:**
- Edit answers after submitting, unless it is sent back
- See other submitters' questionnaires
- See risk scores or tiers
- Open review pages, assignments, templates, third parties, or reassessments

---

## 4. Risk Reviewer

Evaluates submitted questionnaires and records the risk result.

**Navbar:** Dashboard, Workflow. The review page is opened from either one (**Start Review** / **Continue Review** on the Workflow page).

**Can:**
- See questionnaires from **Submitted** onward (Submitted, Under Review, Returned, Approved, Assessed, Completed). Earlier stages are hidden.
- Open a submitted questionnaire. Opening it moves it to **Under Review**.
- Add a comment on any individual answer
- **Send Back for Corrections** with a required reason (status becomes Returned). After the submitter resubmits, a new review cycle starts and the earlier reason is kept.
- **Approve Questionnaire** (status becomes Approved)
- After approval, score each text answer from 0 to 100 and add overall notes (status becomes Assessed). Choice answers score automatically. The total and the tier (Low / Medium / High) are calculated from the weights and thresholds the Risk Manager set in the template. Text scores can be updated while the questionnaire is Assessed; each save is kept as history.
- After scoring, **add mitigation actions** (description, owner, due date, status: Not Started, In Progress, or Completed) and update them. Marking one Completed records today's date.

**Can't:** assign questionnaires, mark a questionnaire Completed, manage reassessments, or score a questionnaire that hasn't been approved or is already Completed.

Reviewers aren't assigned to specific questionnaires: any Risk Reviewer can pick up any submitted questionnaire.

---

## How the Roles Work Together

```
Risk Manager    assigns a questionnaire for a third party to a Risk Submitter
      ↓
Risk Submitter  answers it, saves drafts, submits
      ↓
Risk Reviewer   reviews and comments ──→ sends back with a reason ──→ Risk Submitter corrects and resubmits
      ↓                                                                     (back to the reviewer)
Risk Reviewer   approves, records the risk score, adds mitigation actions
      ↓
Risk Manager    marks it Completed → next reassessment is scheduled from the risk tier
      ↓
Risk Manager    is reminded when the reassessment is due and starts a new assignment

Admin           manages user accounts and can view everything
```

The full status-by-status process is in [workflow.md](workflow.md).

---

## Approval: Designed vs. Built

The original design made approval a function rather than a role: the Risk Manager would pick an **approver** (a Risk Reviewer or a Risk Manager) for each questionnaire, and that approver's approval would close the assessment.

**What is built:** the Risk Reviewer approves the *submission* on the review page, which is required before scoring, and the **Risk Manager closes** every questionnaire with Mark Completed. There is no per-questionnaire approver field. Whether this is enough is an open question for the client.

---

## Demo Accounts

`database/sample_data.sql` creates one or more accounts per role. All use the password `Password123!`.

| Email | Name | Role |
|---|---|---|
| `admin@example.com` | Dov Admin | Admin |
| `manager@example.com` | Riley Manager | Risk Manager |
| `jsmith@example.com` | Jordan Smith | Risk Submitter |
| `mlee@example.com` | Maya Lee | Risk Submitter |
| `dcohen@example.com` | Dana Cohen | Risk Reviewer |
| `sam.patel@example.com` | Sam Patel | Risk Reviewer |
