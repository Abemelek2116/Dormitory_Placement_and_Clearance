# Phase 4 — Test plan and register

## Scope

This register organizes test cases for the five project phases' final testing stage. The test suites are source artifacts. A case is **not Passed** until it has been executed and its actual result recorded.

## Current automated test inventory

| Layer | Source coverage | Declared cases | Execution status |
|---|---|---:|---|
| Django unit/service/API tests | 15 test modules across 9 Django apps | 107 | Not run / environment blocked |
| React/Vitest unit tests | API health, API client, role navigation | 14 | Not run / dependencies blocked |
| Playwright browser tests | Public login, onboarding, skip link, password visibility, mobile widths | 8 | Not run / dependencies and browser install blocked |
| **Total declared automated cases** | | **129** | **No runtime pass claim** |

## Backend test suite map

| Test ID range | Module | Main coverage |
|---|---|---|
| BE-CORE-001–005 | `apps/core/tests/` | Health endpoint, database connectivity, CSRF bootstrap, custom user model, session authentication, PostgreSQL settings |
| BE-AUTH-001–010 | `apps/accounts/tests/` | Inactive login rejection, role payload, admin-only staff operations, staff lifecycle, separate receipt-verifier permission, proctor account lifecycle and password change |
| BE-REG-001–013 | `apps/students/tests/` | Matching registration, mismatches, privacy-safe status, activation/rejection, corrected roster retry, authoritative record correction and import preview/duplicates |
| BE-DORM-001–019 | `apps/dormitories/tests/` | Blocks/rooms/beds, inactive parent prevention, historical identity protection, role/block scope, occupancy derivation, gender compatibility, proctor assignments and PostgreSQL uniqueness constraints |
| BE-PLACE-001–025 | `apps/placements/tests/` | Preview without reservation, gender eligibility, commit revalidation, one-time commit, stale preview rejection, optional batch/department rules, manual placement, assignment uniqueness, transfer approval/rejection/rollback and concurrent allocation |
| BE-INV-001–007 | `apps/inventory/tests/` | Proctor block scope, issue-time policy snapshots, partial returns, over-return rejection, damaged/missing quantity validation and student record isolation |
| BE-CLR-001–012 | `apps/clearance/tests/` | Request/resubmission, closed-year clearance, proctor scope, return requirements, fresh inspection, receipt-policy gates, approved-inventory immutability, policy snapshots and bed-release policy |
| BE-NOTIF-001–005 | `apps/notifications/tests/` | Owner-only notification access, mark-read, read-all and unread filtering |
| BE-REPORT-001–011 | `apps/reports/tests/` | Role restrictions, empty report, input validation, sort allowlist, academic-year filter access, dashboard authorization and CSV formula neutralization |

The exact executable test names are in the corresponding `test_*.py` files. The ranges above group the cases by requirement area; they are tracking identifiers, not Django test method names.

## Frontend unit tests

| Test ID | File | Purpose |
|---|---|---|
| FE-API-001–004 | `src/api/health.test.ts` | Healthy API, degraded database, network failure and CSRF token forwarding |
| FE-API-005–009 | `src/api/client.test.ts` | Safe GET behavior, validation error conversion, token reuse, token rotation and network failure |
| FE-NAV-001–005 | `src/app/roleNavigation.test.ts` | Student/coordinator/proctor navigation targets, conditional receipt link, and absence of a quick-nav for administrators |

## Playwright browser tests

| Test ID | Test name / behavior | Test type |
|---|---|---|
| E2E-PUB-001 | Public login shows labelled controls and onboarding actions | Browser smoke/accessibility |
| E2E-PUB-002 | Keyboard skip link moves to authentication content | Keyboard navigation |
| E2E-PUB-003 | Password visibility control toggles input type | UI interaction |
| E2E-PUB-004 | Student registration shows required identity/password fields | Form accessibility |
| E2E-PUB-005 | Registration status form is reachable and labelled | Navigation/form |
| E2E-RESP-001 | No page-level horizontal overflow at 375px | Responsive |
| E2E-RESP-002 | No page-level horizontal overflow at 768px | Responsive |
| E2E-RESP-003 | No page-level horizontal overflow at 1280px | Responsive |

These public-interface tests intercept the unauthenticated session and health endpoints. They are intentionally frontend smoke tests; they do not substitute for real Django API integration tests or the authenticated journeys below.

## Manual system and end-to-end acceptance cases

The following complete journeys must be run with a configured PostgreSQL database and authorized demonstration accounts.

| Test ID | Role | Steps | Expected result |
|---|---|---|---|
| SYS-ADMIN-001 | Administrator | Login; create staff; import a fictional roster; preview and commit; review a registration; configure blocks, rooms, individual beds and proctor scope | Data persists; invalid roster rows are reported; permissions and audit records are correct |
| SYS-COORD-001 | Coordinator | Configure an academic year; enable/disable optional rules; preview; review unplaced reasons; commit; manually place eligible student; approve/reject a transfer | No incompatible or duplicate active assignments; history and reports update from database |
| SYS-PROCTOR-001 | Proctor | Login; open assigned block; issue an item; record partial return; record missing/damage; inspect clearance; approve/hold | Only assigned-block records are accessible; inventory and clearance state persist |
| SYS-VERIFIER-001 | Authorized verifier | Open receipt queue; record reference, outcome and remarks; attempt operation without permission using a second account | Authorized verification creates a separate audit/history record; unauthorized request is denied |
| SYS-STUDENT-001 | Student | Register against fictional roster; await activation; login; view placement/property; request transfer; submit clearance; view hold/approval; print slip after approval | Student sees only own records; slip unavailable before approval; approved slip fields match database |
| SEC-001 | Student | Change student ID in API path/query to another student's record | No other student's information is returned or modified |
| SEC-002 | Proctor | Change block identifier to an unassigned block in URL/API | Request is denied or returns a non-disclosing not-found response |
| SEC-003 | Proctor | Attempt receipt verification without `clearance.verify_payment` | Server denies the operation |
| SEC-004 | Any role | Attempt role escalation through profile or staff API | Server rejects the change |
| CON-001 | Two coordinators | Simultaneously assign the same available bed to different students | Exactly one assignment commits; the other is rejected cleanly |
| CON-002 | Two coordinators | Simultaneously assign one student to different beds in the same academic year | At most one active assignment persists |
| CON-003 | Coordinator | Force a destination-bed conflict during transfer commit | Transaction rolls back and original assignment/history remain intact |
| CON-004 | Proctor/verifier | Attempt approval while required property/payment condition remains unresolved | Approval is rejected with a specific blocker |

## Data and environment rules

- Use only fictional, clearly labelled demonstration records.
- Run database-constraint and transaction/concurrency cases against PostgreSQL, not SQLite.
- Use a separate test database; do not point automated tests at a university or personal database.
- Save actual command output, date, environment/version information and test evidence.
- Do not mark a test passed based on a source review, expected output or successful server startup.
