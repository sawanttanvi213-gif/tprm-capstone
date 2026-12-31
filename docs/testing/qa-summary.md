# TPRM Proof of Concept: QA Testing Summary

**Project:** Third-Party Risk Management System
**Testing date:** November 10, 2026
**Branch:** main
**Commit:** 774dd8a
**Testing environment:** Python unittest, Flask test client, temporary SQLite database (automated); local MySQL (manual end-to-end UI testing)

## Testing Objectives
Validate application functionality, workflow transitions, database integrity, weighted risk scoring, and user access restrictions.

## Areas Tested

### 1. Database and Dashboard Validation
- Dashboard behavior, status normalization, filtering, and counts.
- Database integrity and questionnaire assignment validation.
- Saved assessment records and risk scores.

### 2. Authentication and Role-Based Access
- Access restrictions for Admin, Risk Manager, Risk Submitter, and Risk Reviewer.
- Unauthorized operations and record-level access restrictions.

### 3. Questionnaire and Approval Workflow
- Questionnaire submission and response persistence.
- Reviewer approval and workflow transitions.
- Assessment restrictions before approval.

### 4. Weighted Risk Scoring
- Section and question weights.
- Answer risk values and reviewer-scored text responses.
- Weighted total calculations and risk-tier thresholds.
- Validation of incomplete or invalid scoring configurations.
- All 10 weighted scoring tests passed.

### 5. Mitigation and Reassessment
- Mitigation action creation and updates.
- Reassessment scheduling and alerts.
- Risk-tier-based reassessment intervals.

## Automated Test Results

- Total tests discovered: 62
- Passed: 61
- Skipped: 1
- Failed: 0
- Result: OK (skipped=1)

The skipped test requires a separate disposable MySQL database for integration testing.

**Note on `test-results.txt`:** the saved log in this folder is from an older run of 33 tests. It is not the output of the 62-test run reported above.

## Manual End-to-End Testing

Manual end-to-end UI testing was completed separately on November 10, 2026, on the integrated main branch using local MySQL. It verified:

- The full questionnaire lifecycle.
- A weighted risk score of 82 (High).
- Mitigation status progression.
- Reassessment scheduled for May 10, 2027.

## Testing Limitations
- Most automated tests use temporary SQLite databases.
- The automated run did not include the MySQL integration test (the one skipped test). MySQL was covered by the manual end-to-end testing above.
- The automated suite does not constitute a complete production security audit.
- Client approval of final scoring thresholds and reassessment intervals should be confirmed.

## Conclusion
On November 10, 2026, the automated test suite completed successfully on main at commit 774dd8a, with 61 tests passed, one skipped, and zero failures. Manual end-to-end UI testing on local MySQL was completed separately the same day.
