# TPRM Questionnaire Workflow

This document describes the end-to-end process **as implemented**: assigning a questionnaire, answering it, reviewing it, scoring the risk, tracking mitigation, closing it, and scheduling reassessment. For what each role can do, see [user-roles.md](user-roles.md).

Status names and the allowed moves between them are defined once in [app/workflow.py](../app/workflow.py), and every page uses those rules, so a step can't be skipped.

---

## The Eight Statuses

```
Assigned → In Progress → Submitted → Under Review → Approved → Assessed → Completed
                             ↑             │
                             └─ Returned ←─┘
```

| # | Status | Who moves it here | How |
|---|---|---|---|
| 1 | **Assigned** | Risk Manager | Assigns a questionnaire on the **Assignments** page |
| 2 | **In Progress** | Risk Submitter | Clicks **Save Draft** |
| 3 | **Submitted** | Risk Submitter | Clicks **Submit Questionnaire** (or **Resubmit Questionnaire** after a send-back) |
| 4 | **Under Review** | Risk Reviewer | Opens the submitted questionnaire (**Start Review**) |
| 5 | **Returned** | Risk Reviewer | Clicks **Send Back for Corrections** with a reason |
| 6 | **Approved** | Risk Reviewer | Clicks **Approve Questionnaire** |
| 7 | **Assessed** | Risk Reviewer | Saves a risk score (**Save Risk Score and Mark Assessed**) |
| 8 | **Completed** | Risk Manager | Clicks **Mark Completed** on the **Workflow** page |

Allowed moves:

| From | To |
|---|---|
| Assigned | In Progress, Submitted |
| In Progress | In Progress (more drafts), Submitted |
| Submitted | Under Review |
| Under Review | Returned, Approved |
| Returned | Returned (more corrections), Submitted |
| Approved | Assessed |
| Assessed | Completed |
| Completed | (none, final) |

Older records saved with the database default status `Draft`, or with no status, are treated as **Assigned**.

---

## Step by Step

### 1. Build a questionnaire template (Risk Manager)

On **Questionnaires**, the Risk Manager creates a template with sections, questions, and answer options. Question types are single choice (radio), dropdown, short text, and long text, and each question can be marked required.

Once a template has been assigned, its questions are **locked**, because answers and comments point to specific questions. To change a locked template, the manager clicks **Create New Version**, which makes an editable copy.

### 2. Assign it (Risk Manager) → Assigned

On **Assignments**, the manager picks a template, a third party, a Risk Submitter, and an optional due date. Each assignment is a separate *questionnaire instance* with its own answers and status, so the template stays reusable.

An assignment can be cancelled until the submitter starts it.

### 3. Answer it (Risk Submitter) → In Progress → Submitted

The submitter opens the questionnaire from **Workflow** (**Open Questionnaire**). **Save Draft** keeps their answers and moves it to In Progress. **Submit Questionnaire** checks that every required question is answered, then moves it to Submitted. After that the answers are read-only.

Past the due date, a questionnaire is flagged **Overdue**. The Dashboard shows the flag only while it is waiting on the submitter (Assigned, In Progress, or Returned); the Workflow page shows it at any status before Completed.

### 4. Review it (Risk Reviewer) → Under Review

When a Risk Reviewer opens a submitted questionnaire, it moves to Under Review. The reviewer sees every answer and can add a comment on any of them.

The reviewer then makes a decision.

### 5a. Send back for corrections → Returned → Submitted

If answers need to be fixed, the reviewer writes a reason (required) and clicks **Send Back for Corrections**. The questionnaire becomes **Returned**:

- The submitter sees the reviewer's reason at the top of the questionnaire, and the answers become editable again.
- The submitter can save drafts (it stays Returned) and then clicks **Resubmit Questionnaire** (back to Submitted).
- When a reviewer opens it again, a **new review cycle** starts. The earlier send-back reason is kept for the record.

This can repeat as many times as needed.

### 5b. Approve → Approved

If the answers are acceptable, the reviewer clicks **Approve Questionnaire**. Approval is required before a risk score can be recorded.

### 6. Score the risk (Risk Reviewer) → Assessed

The scoring rules come from the questionnaire template. The Risk Manager sets them in the Questionnaire Builder, much like weighting assignment groups in Canvas:

- **Section weight:** the section's share of the total score. Section weights add up to 100%.
- **Question weight:** the question's share of its section. In a section with weight above 0, question weights add up to 100%. A question's share of the total is section % × question %. Use 0% for a section or question that isn't scored.
- **Answer risk values:** each answer option of a weighted choice question gets a value from 0 (no risk) to 100 (highest risk).
- **Risk tiers:** the lowest score for **Medium** and **High**. Low always starts at 0. New templates start at Medium 40 and High 70.

The builder shows running totals and won't save a template until the weights add up. A template without complete scoring rules can't be assigned.

On the review page, the **Risk Assessment** table lists every weighted question with its answer, its share of the total, and its risk score:

- **Choice answers** score from the chosen option's risk value.
- **Text answers** are scored 0-100 by the reviewer.
- **Unanswered weighted questions** count as 100 (highest risk).

Total score = sum of (question's share of the total × its risk score ÷ 100), from 0 to 100. The page shows the total and tier as the reviewer types. The reviewer can't override the calculated total. Clicking **Save Risk Score and Mark Assessed** saves the total, the tier, the reviewer's text scores, and optional notes.

Example: Security 60% (MFA question 50%, access-controls text 50%) and Continuity 40% (DR plan question 100%). Answering MFA "No" (risk 100), a reviewer score of 40 for access controls, and leaving the DR plan blank gives 30 + 12 + 40 = **82**, which is High with tiers at 40 and 70.

The rules live in [app/risk.py](../app/risk.py) (`scoring_errors()`, `breakdown()`, `tier_for()`).

The score can be **updated** while the questionnaire is Assessed. Every save is kept as history, and the dashboard shows the latest one. A questionnaire can't be scored before approval or after it is Completed.

### 7. Track mitigation (Risk Reviewer)

Once a score is recorded, the reviewer can add **mitigation actions** on the review page for risks that need follow-up. Each action has:

- a description (required)
- an owner and a due date (optional)
- a status: **Not Started**, **In Progress**, or **Completed**

Actions can be edited at any time. Marking one Completed records today as its completion date, and reopening it clears that date. Actions belong to the questionnaire's assessment, so re-scoring keeps them attached.

Mitigation actions don't block closing the questionnaire: a questionnaire can be marked Completed while actions are still open.

### 8. Close it (Risk Manager) → Completed

When a questionnaire is Assessed, the Risk Manager clicks **Mark Completed** on the **Workflow** page. This is the only status that is set from the Workflow page.

### 9. Reassessment is scheduled automatically

Marking a questionnaire Completed schedules the **third party's next reassessment** from its latest risk tier:

| Tier | Next reassessment |
|---|---|
| High | 6 months |
| Medium | 12 months |
| Low | 24 months |

> **Placeholder.** These intervals are a stand-in until the client confirms the real frequency. They are defined in [app/reassessment.py](../app/reassessment.py) (`INTERVAL_MONTHS`).

If the questionnaire has no risk score, no reassessment is scheduled.

### 10. Monitoring and reminders

Each scheduled reassessment is labelled:

- **Overdue:** the due date has passed
- **Due soon:** due within the next 30 days (`DUE_SOON_DAYS`)
- **Scheduled:** further out

Risk Managers and Admins see reminders in three places: a badge on the **Reassessments** navbar link (counting overdue and due-soon ones), a reminder banner on the **Dashboard**, and the **Reassessments** page itself. Alerts are in-app only; no emails are sent.

On the Reassessments page, the Risk Manager can **Reschedule** or **Cancel** a reassessment, or click **Start Reassessment**, which opens Assignments with that third party selected.

### 11. The cycle repeats

The new questionnaire goes through steps 2–8 like any other. When it is marked Completed, the third party's open reassessment is closed (it has been done) and the next one is scheduled from the new tier.

---

## Where Each Step Is Visible

| Page | What it shows |
|---|---|
| **Dashboard** | Status counts (one card per status, click to filter), each questionnaire's status, dates, review progress, risk score and tier, and upcoming / overdue reassessments. Each role sees only what it is allowed to (see [user-roles.md](user-roles.md)). |
| **Workflow** | Every questionnaire with a progress bar, key dates, an Overdue flag, and the next action for the current user |
| **Review page** | Answers, comments, the send-back / approve decision, risk score, and mitigation actions (Risk Reviewers; Admin view-only) |
| **Reassessments** | Scheduled reassessments with their alert level (Risk Managers; Admin view-only) |

---

## Still Open with the Client

These parts of the process work today with placeholder rules or a simplified design, and need the client's confirmation:

- **Risk scoring criteria:** the 0–100 score and tier thresholds are placeholders.
- **Reassessment frequency:** the 6 / 12 / 24 month intervals are placeholders.
- **Who closes an assessment:** the original design had a separate approver chosen per questionnaire who would close it. Today the reviewer approves the submission and the Risk Manager closes it.
- **Mitigation sign-off:** reviewers add and close actions with no separate approval step.
- **Notifications:** reminders are in-app only; email is not built.
