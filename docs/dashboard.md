# Assessment Status Dashboard (Issue #8)

The home page reads current records on every request. Refresh or return to `/`
after saving a response, starting a review, saving comments, or advancing the
workflow. Use the workflow cards (one per status, eight in all) or the status dropdown to filter assignments;
summary counts and risk tier totals continue to cover all assignments.

- Workflow names and legacy `Draft` normalization come from `app/workflow.py` (#5).
- One table row represents one questionnaire assignment, not an assessment record.
- Dates are the stored assignment, due, submission, review, and assessment dates.
  Missing dates show a dash. Response overdue applies only before submission.
- Review progress is completed review records out of total review records.
  Comments do not imply an answer has been evaluated, so no review percentage is inferred.
- The latest assessment is chosen by assessment date, then assessment ID. Its
  latest stored risk result is chosen by risk score ID. Multiple reviews or scores
  do not multiply dashboard rows. A new unscored assessment does not inherit an
  older assessment's risk result.
- Scores, tiers, notes, and rationale are displayed as stored, including score 0.
  Missing results show `Not assessed`; workflow `Assessed` does not create results.
- The risk summary counts stored tiers for the latest assessment per assignment,
  across all workflow stages. Assignments without a tier are counted separately.
- Reassessments show up to five saved, uncompleted `Scheduled` records with a date,
  ordered earliest first (including overdue schedules). This page creates no schedules.
- Questionnaire links use the response page; review links appear only at or after
  submission. `Start review` uses the existing review route, which may create a
  review and change Submitted to Under Review. Loading the dashboard itself is read-only.

## What each role sees

The dashboard requires a login, and its rows, counts, buttons, and panels depend on
the user's role (see [user-roles.md](user-roles.md)):

- **Admin** and **Risk Manager** see every assignment and all panels. Only the Risk
  Manager gets Assign Questionnaire. Both can view questionnaires read-only; Admin
  can also view reviews.
- **Risk Submitter** sees only questionnaires assigned to them, with no risk results
  or reassessments.
- **Risk Reviewer** sees only Submitted, Under Review, Returned, Approved, Assessed,
  and Completed questionnaires, with review links and the risk tier panel.

Nothing writes risk scores yet, so the risk panels show `Not assessed` until the
risk scoring feature (#7) writes Assessment and RiskScore records.

## Validation

Install the existing requirements, then run:

```sh
python -m unittest discover -s tests -v
```

The regression suite uses a disposable SQLite database derived from the checked-in
schema and adapts query placeholders. It runs the real Flask response, review,
comment, and workflow routes and verifies persisted changes on subsequent dashboard
requests. It also covers filtering, legacy statuses, missing results, score zero,
multiple assessments/reviews/scores, escaping, empty data, and connection errors.
It does **not** validate the MySQL driver/server.

For local MySQL verification, use your existing configured database (do not rerun
the destructive schema script over team data):

1. As the Risk Manager, assign a questionnaire and reload `/`: Assigned count and row increase.
2. As that Risk Submitter, save a response draft and reload: In Progress.
3. Submit required answers and reload: Submitted and submission date appear.
4. As a Risk Reviewer, follow Start review and reload: Under Review, with an open review record.
5. Save reviewer comments and reload: status remains Under Review.
6. As the Risk Reviewer, approve the questionnaire, then save a risk score and reload:
   Approved, then Assessed with the score and tier.
7. As the Risk Manager, click Mark Completed on Workflow and reload: Completed, and
   the third party appears under upcoming reassessments.
8. Check each status filter, an empty filter result, and an assignment with missing
   dates. Verify any existing stored assessment/score against the table values.

The tests log in as a user of each role, so they also cover what each role can see
and open.
