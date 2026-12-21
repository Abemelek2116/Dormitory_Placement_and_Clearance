# Milestone E — Verification status

**Status:** Source implementation added. Runtime tests and PostgreSQL integration remain unverified.

## Static checks executed in the current workspace

| Check | Actual result | Status |
|---|---|---|
| Python `compileall` for backend | All Python files compiled without syntax errors | Passed |
| Python AST parse | 108 Python source files parsed; 0 syntax errors | Passed |
| TypeScript/TSX transpile syntax scan | 27 `.ts`/`.tsx` files scanned; no syntax diagnostics | Passed |
| Frontend JSON configuration parsing | `package.json`, `tsconfig.json`, `tsconfig.app.json`, `tsconfig.node.json` parsed successfully | Passed |
| `frontend/node_modules` availability | Dependencies are not installed in this workspace | Blocked |
| Django/DRF runtime import | Django and DRF are not installed in the project virtual environment | Blocked |
| Django `manage.py check` | Cannot execute without Django | Blocked |
| Django migration generation/application | Not run; requires Django and PostgreSQL configuration | Not Run |
| Django inventory/clearance service and API tests | Added/updated, including student-owned inventory API scoping; cannot run without Django and PostgreSQL | Not Run |
| PostgreSQL locking/transaction behavior | No PostgreSQL server/client is available in this workspace | Not Run |
| React TypeScript project typecheck (`npm run typecheck`) | Executed; blocked because `vite/client` and `node` type declarations are unavailable without the installed frontend dependencies | Blocked |
| Vite production build (`npm run build`) | Executed; TypeScript build step stops on the same missing Vite/Node type declarations before Vite can build | Blocked |
| Playwright browser workflows | Browser dependencies and a running app are not available | Not Run |
| ZIP archive integrity | Verified after final packaging with `unzip -t` | Passed |

## Test coverage added or updated

### Inventory tests

- Proctor may issue property only within an assigned active block.
- Return quantities cannot exceed outstanding issued quantities.
- Missing quantities cannot exceed the currently outstanding quantity.
- Damaged quantities must be backed by property previously recorded as returned.
- The issue-time `must_return` policy is snapshotted and cannot be silently rewritten by catalog edits.
- The student inventory API returns only the authenticated student's own issue records and exposes the issue-time return-policy snapshot.

### Clearance tests

- Student submits and resubmits a held request; event history is retained.
- A proctor cannot inspect another block's request.
- Returnable property must be accounted for when policy requires it.
- A held/resubmitted request requires a fresh inspection after resubmission.
- Inventory changes after inspection invalidate the inspection snapshot.
- Approval succeeds only after inspection and applicable requirements are satisfied.
- Damage/missing payment policy `null` blocks approval until confirmed.
- A proctor role alone cannot verify receipts; a separately authorized user can.
- Approval records the exact clearance-policy snapshot used for the decision.
- Inventory issue, return and damage operations are blocked after approval.
- Bed release occurs only when the policy explicitly says `true`.

These tests are **Not Run** until the Django/PostgreSQL test environment is available. They must not be reported as passed based on source inspection.

## Manual verification procedure on Windows

From the repository root, after creating `.env`, installing the pinned Python packages and configuring PostgreSQL:

```cmd
cd backend
..\.venv\Scripts\activate
python manage.py check
python manage.py makemigrations
python manage.py migrate
python manage.py test apps.inventory apps.clearance apps.accounts
```

In a second CMD window, after `npm install` in `frontend`:

```cmd
npm run typecheck
npm test
npm run build
```

Then verify the complete administrator, verifier, proctor and student journeys in the browser. Record actual output, date and environment before changing any test status to Passed or Failed.

## Known limitations

- University policies for damaged/missing fees, receipt validation, item return requirements and bed release still require confirmation.
- The system records verifier assertions; it does not connect to a bank or independently authenticate paper receipts.
- Full API/database behavior, including student inventory queryset isolation, remains unverified until the tests run against the configured PostgreSQL environment.
- The student portal and proctor workspace now display `must_return_at_issue`; the student API scope test is added but remains Not Run.
- Full API/database behavior, concurrency behavior, React type safety, production build and browser workflows are not yet verified.
