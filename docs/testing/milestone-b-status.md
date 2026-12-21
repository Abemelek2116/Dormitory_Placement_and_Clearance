# Phase 3 — Milestone B verification record

Date: 11 December 2026

## Scope implemented in source

- Account/session API and staff account management.
- Official roster preview/commit services for CSV and XLSX.
- Student self-registration and administrator activation/rejection.
- Student self-profile endpoint.
- Administrator-paginated official roster search and audited correction endpoint/UI.
- Superseded-registration state and a retry path after an official roster correction.
- Append-only audit event model/service and administrator-only recent activity API/UI.
- React login, registration, registration-status, password-change, admin roster import with custom header mapping, registration review, staff account, audit activity, and student profile screens.
- Backend automated tests for login, staff authorization, roster preview/commit, duplicate rows, student registration, activation, mismatch handling, corrected-roster resubmission, and audited roster corrections.

## Checks executed in the current build workspace

| Check | Result | Evidence |
|---|---|---|
| Python compileall | Passed | `python -m compileall -q backend` |
| Python AST parse | Passed | 52 Python files parsed without syntax errors (updated after final roster-correction additions) |
| `frontend/package.json` JSON parse | Passed | Parsed using Python JSON parser |
| TypeScript/TSX transpilation | Passed | Global TypeScript 5.8.3 transpiled 20 `.ts`/`.tsx` source files with zero syntax diagnostics; not a full project typecheck. |
| Django system check | Blocked | Executed `python manage.py check`; failed because Django is not installed in this workspace. |
| Django tests | Not Run | Requires Django/DRF dependencies and a PostgreSQL test database |
| Migrations | Not Run | Requires Django and PostgreSQL |
| React typecheck/build | Not Run | Frontend npm dependencies are not installed |
| Browser tests | Not Run | No running full application stack in this workspace |

## Important limitations

- The official university roster schema has not been supplied. The import currently requires five mapped fields: student ID, full name, gender, department and batch. A custom header mapping is available in the administrator screen and API.
- CSV must be UTF-8; Excel support is `.xlsx` only (not legacy `.xls`).
- Actual university gender values and the registration activation/identity-check procedure remain unconfirmed.
- Account activation is administrator-controlled. A roster match alone does not prove that the registrant is the rightful student.
- The student self-profile currently exposes the verified roster fields and one editable contact field; placement and clearance information is not implemented yet.
- Administrators can correct official roster name/gender/department/batch values with a mandatory explanation; changing an official student ID remains outside this correction endpoint and requires a separately controlled policy.
- Email-based password reset is not configured because no university-approved recovery channel has been supplied; authenticated password change is implemented.

No test is marked Passed unless the applicable command was executed successfully. Static parsing is not a substitute for Django tests, PostgreSQL migrations, frontend typechecking, or browser testing.
