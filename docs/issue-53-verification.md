# Issue #53 integration verification

Base: main `6a16600565e3e26208e96c053d985626a3aa3333` (includes PRs #63 and #64).
Branch: `issue-53-integration-fixes`.
PRs #65 and #66 remain open; their assignment-integrity and role-permission
SQLite suites were inspected, not copied or merged. No AGENTS.md was present
in the repository or the searched Documents parent directories. README,
setup/reset scripts, schema, role/workflow docs and existing tests were read.
The workspace was initially empty; a fresh clone preserved existing checkouts.

## Reproduced bugs and fixes

1. **Cleared draft answers reappear.** Save an answer, clear its text/select
   field, save, then reopen: the previous Response row was retained. Blank
   fields now delete the corresponding draft answer. Required-field submission
   validation remains enforced. SQLite tests cover reopening cleared text;
   MySQL checks cover cleared optional select and textarea rows.
2. **Invalid choice values can submit incomplete questionnaires.** Submit a
   nonnumeric option, a nonexistent ID, or an option belonging to another
   question. The route previously skipped that answer but still saved other
   answers and advanced status. Every supplied choice is now checked against
   its question's loaded options before any response/status writes. Regression
   tests cover draft and submit requests, unchanged state on rejection, and
   successful submission with a valid option.
3. **Editing a completed mitigation changes its completion date.** Complete an
   action on an earlier date, then edit its owner while retaining Completed:
   the original date was overwritten with today. Updates now preserve that
   date while completed, clear it when reopened, and set today on recompletion.
   Both SQLite and MySQL checks verify persisted dates and owner updates.

The three regression tests failed against the original route implementations
before fixes. Changes preserve Flask/MySQL, existing permissions and placeholder
scoring. No send-back, approval or client scoring features were implemented.

## Automated checks

- Baseline: 31 existing SQLite tests passed.
- After fixes: 34 SQLite tests passed (31 existing + 3 regression tests).
- Combined run: 35 tests passed, including the opt-in real MySQL scenario.
- After strengthening MySQL persistence/count assertions: MySQL scenario passed
  again (1 test, 2.197 seconds).
- `git diff --check` passed.

SQLite suite:

```sh
python -m unittest discover -s tests -v
```

Real MySQL suite (supply connection settings through the environment):

```sh
ISSUE53_MYSQL_TEST=1 python -m unittest discover -s tests -p test_mysql_integration.py -v
```

The MySQL suite uses the real Flask routes, flask-mysqldb driver, and checked-in
MySQL schema. It creates a unique `issue53_test_<uuid>` database and drops only
that database in cleanup. It never resets an existing database.

### Real MySQL coverage

Docker official `mysql:8.4`, server 8.4.13, bound to loopback port 3307:

- All four roles log in and load dashboards/workflow; representative forbidden
  routes and Admin write restrictions return expected responses.
- Create and update a two-section questionnaire containing radio, select, text
  and textarea questions; reload structure/options; assign it to an internal
  submitter; reject edits after assignment; clone and retrieve version 2.
- Save/reopen drafts, clear persisted optional answers, reject invalid choice
  submission without changing status, and submit valid answers.
- Start review, save/reload comments, save scores 20 then 80, and verify the
  latest dashboard score/tier/notes, Assessed count and completed review count.
- Create mitigation with owner/target date/status/completion date, update owner
  without overwriting completion date, reopen and verify date clearing; reject
  an Admin mutation.
- Mark Completed, verify High-tier schedule, reschedule to overdue and due-soon
  dates, verify reminder/list text, cancel and verify persisted status.
- Assignment and workflow JSON list queries execute on MySQL.
- Local HTTP `/api/health` returned database connected.

## Browser verification and remaining work

**Browser/UI verification is blocked, not passed.** The in-app browser initially
reported connection refused before the Flask server was ready. After startup,
new local login tabs repeatedly timed out attaching their browser webviews;
the stale error tab could not be recovered through the browser API. The local
HTTP health request and automated MySQL route tests succeeded independently.

Before closing #53, run browser checks against MySQL for builder editing,
reordering and new-version controls; assignment dropdowns and reassessment
preselection; draft clearing/reopening/submission; comments and scores;
mitigation updates; workflow buttons; dashboard filters/counts/links; and
reassessment alerts/actions across all four roles. Inspect console errors and
refresh persisted data. These JavaScript interactions, visual states and
browser navigation have not been verified by Flask's test client.

Use **Refs #53**, not a closing keyword. No merge is authorized.

## Database safety

The existing local root account rejected passwordless access. Attempts to
initialize fresh databases with both installed mysqld 26.7 binaries crashed;
their data directories were isolated scratch paths. After Docker Desktop was
started, verification used a newly created disposable container/database.
The destructive reset_demo.sh was inspected and never executed. The sample
script's hardcoded USE tprm_db failed inside the disposable container; no
existing user database was reset. Browser test users were then seeded explicitly
in the disposable database. No credentials or .env files are included.
