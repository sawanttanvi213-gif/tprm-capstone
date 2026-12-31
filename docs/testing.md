# Testing and Validation

This document records how the application is tested and the results of the end-to-end validation run before the development freeze.

---

## Automated Tests

```bash
python -m unittest discover -s tests -v
```

The tests run against a temporary SQLite database built from `database/schema.sql`, so they don't need MySQL and never touch `tprm_db`. They exercise the real Flask routes and templates, logged in as each role.

| File | What it covers |
|---|---|
| `tests/test_dashboard.py` | Login requirement; dashboard data, counts, and filters for every status; role-based visibility; the full flow from assignment through response, review, approval, risk score, and completion; risk score validation and tiers; HTML escaping |
| `tests/test_weighted_scoring.py` | Builder saving and validating section/question weights, answer risk values, and tier thresholds; new versions keep the rules; templates without scoring can't be assigned; weighted totals from option values, reviewer text scores, and unanswered questions; text answers must be scored; old templates can't be scored |
| `tests/test_reassessment.py` | Reassessment dates by risk tier; scheduling when a questionnaire is Completed; closing the previous reminder when a new assessment is completed; Overdue / Due soon alerts on the Reassessments page, Dashboard, and navbar; reschedule and cancel; role access |
| `tests/test_mitigation.py` | Creating and updating mitigation actions; completion date set and cleared; validation of empty descriptions and invalid statuses; unknown records; only Risk Reviewers can change actions |

**Result (November 6, 2026): 35 tests, all passing.**

---

## End-to-End Validation on MySQL

**Date:** November 6, 2026 · **Database:** fresh `tprm_db` built with `scripts/reset_demo.sh` · **Method:** scripted run through the real application, logged in with the demo accounts.

The goal was to confirm that the recently merged features (send-back and approval, mitigation tracking, and reassessment scheduling) work **together** with risk assessment, not just one at a time.

| # | Check | Result |
|---|---|---|
| 1 | Reviewer opens a submitted questionnaire → Under Review | Pass |
| 2 | Send back without a reason is refused | Pass |
| 3 | Send back with a reason → Returned | Pass |
| 4 | Submitter sees the send-back reason | Pass |
| 5 | Returned questionnaire becomes editable again | Pass |
| 6 | Resubmit → Submitted | Pass |
| 7 | Reviewer reopens → Under Review, with a new review cycle | Pass |
| 8 | Scoring before approval is refused | Pass |
| 9 | Approve → Approved | Pass |
| 10 | Score 75 → Assessed, tier High | Pass |
| 11 | Reviewer creates a mitigation action | Pass |
| 12 | Empty mitigation description is refused | Pass |
| 13 | Invalid mitigation status is refused | Pass |
| 14 | Marking a mitigation Completed sets its completion date | Pass |
| 15 | Mitigation action shown on the review page | Pass |
| 16 | Risk Manager, Risk Submitter, and Admin can't create mitigations | Pass |
| 17 | Mitigation for an unknown assessment handled without a server error | **Failed → fixed** (see below) |
| 18 | Update of an unknown mitigation handled without a server error | **Failed → fixed** (see below) |
| 19 | Re-scoring keeps the same assessment, so mitigation actions stay linked | Pass |
| 20 | Reviewer can't mark a questionnaire Completed | Pass |
| 21 | Risk Manager marks it Completed | Pass |
| 22 | Reassessment scheduled for the third party 6 months out (High tier) | Pass |
| 23 | Reassessments page shows the third party and its tier | Pass |
| 24 | A Completed questionnaire can't be re-scored | Pass |
| 25 | Overdue reassessment appears in the Dashboard banner | Pass |
| 26 | A second reviewer completes the third party's reassessment questionnaire | Pass |
| 27 | Old reminder closed; new one scheduled 12 months out (Medium tier) | Pass |
| 28 | Overdue banner disappears once the reassessment is done | Pass |
| 29 | Each role's pages load (Admin, Risk Manager, Risk Reviewer, Risk Submitter) | Pass |
| 30 | Each role is blocked from pages it shouldn't use | Pass |

**Overall:** the features work together correctly. Two defects were found and fixed, and two problems with the test and demo setup were corrected.

---

## Issues Found and Fixed

| Problem | Effect | Fix |
|---|---|---|
| `app/routes/mitigations.py` redirected to a page name that doesn't exist (`main.index`) | Submitting a mitigation form for a missing assessment or action crashed with a server error instead of returning to the dashboard | Redirect to `main.dashboard`; covered by `tests/test_mitigation.py` |
| `scripts/reset_demo.sh` scored questionnaire #1 without approving it first | After the approval step was added, the demo reset stopped halfway and left a partly built demo database | The script now approves before scoring, checks that the score was saved, and adds one mitigation action so the demo shows that feature |
| Four tests in `tests/test_dashboard.py` predated the approval step | The suite reported 4 failures on `main` even though the app behaved correctly | Tests updated to approve before scoring and to count all eight statuses |
| Mitigation actions had no automated tests | Regressions would go unnoticed | Added `tests/test_mitigation.py` |

---

## Observations (Not Changed)

These behave as built, but are worth a team decision:

- **Risk Managers can't see mitigation actions.** They appear only on the review page, which is limited to Risk Reviewers.
- **"Overdue" differs between pages.** The Dashboard flags it only while a questionnaire is waiting on the submitter; the Workflow page flags anything past due that isn't Completed.
- **Deleting a third party that has questionnaires** is correctly blocked, but shows a generic error rather than an explanation.
- **Any Risk Reviewer can act on any submitted questionnaire.** Reviewers aren't assigned to specific questionnaires.
