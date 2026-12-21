# Requirements traceability matrix

Status baseline updated 11 December 2026. `Implemented-Not-Tested` means source implementation and integration paths exist, but the complete runtime workflow has not been executed. `Verified` is reserved for actual backend, database, frontend, authorization and relevant workflow test evidence. No requirement in this baseline is marked Verified.

## Functional requirements

| ID | Documented requirement | Primary modules | Current source status | Verification still required |
|---|---|---|---|---|
| FR-01 | Authorized users can log in | accounts | Implemented-Not-Tested | Session, CSRF, logout, password and inactive-account tests |
| FR-02 | Administrator manages staff/proctor accounts | accounts | Implemented-Not-Tested | Staff lifecycle and separate verifier permission tests |
| FR-03 | Administrator creates/updates blocks and room capacities | dormitories | Implemented-Not-Tested | Block/room/bed CRUD, deactivation and physical history tests |
| FR-04 | Administrator imports verified student records | students | Implemented-Not-Tested | CSV/XLSX validation, duplicates, correction, activation and import transaction tests |
| FR-05 | Coordinator performs automatic/manual room placement | placements | Implemented-Not-Tested | Preview/commit, mandatory gender, optional batch/department, stale preview and concurrency tests |
| FR-06 | Coordinator manages room transfer requests | placements | Implemented-Not-Tested | Request/decision permissions, atomic transfer and rollback tests |
| FR-07 | Coordinator views occupancy reports | reports | Implemented-Not-Tested | Current block/room occupancy calculations, filters, sorting, pagination and CSV export tests |
| FR-08 | Proctor views students assigned to the proctor's block | dormitories, placements | Implemented-Not-Tested | Proctor block-scope and direct API/URL isolation tests |
| FR-09 | Proctor records items issued to a student | inventory | Implemented-Not-Tested | Issue quantity, issue condition, actor and assignment scope tests |
| FR-10 | Proctor records damage or missing property | inventory | Implemented-Not-Tested | Returned-vs-outstanding quantity and damage/missing integrity tests |
| FR-11 | Proctor approves or holds clearance | clearance | Implemented-Not-Tested | Inspection freshness, policy checks, role separation and decision history tests |
| FR-12 | Student views room assignment and clearance status | students, placements, clearance | Implemented-Not-Tested | Student isolation, no-placement and no-request states |
| FR-13 | Student submits clearance and prints approved slip | clearance | Implemented-Not-Tested | Submission, hold/resubmit, approval-only slip and ownership tests |
| FR-14 | Role dashboards and printable summary reports | reports | Implemented-Not-Tested | Real DB-derived metrics, role-specific scoping, report printing and exports |

## Non-functional requirements

| ID | Quality requirement | Planned / implemented control | Current verification state |
|---|---|---|---|
| NFR-01 | Security | Django sessions, CSRF, role/object permissions, student ownership, proctor block scoping, separate receipt permission | Implemented-Not-Tested; direct API authorization suite pending |
| NFR-02 | Usability | Four role interfaces, shared components, clear empty/loading/error and status messages, responsive layout | Source implemented; manual accessibility and browser review pending |
| NFR-03 | Reliability | PostgreSQL constraints, atomic services, historical record protection, backup guidance | Source implemented; migrations, DB and restore tests pending |
| NFR-04 | Performance | Database-level report pagination, export limits, indexes and query scoping | Source implemented; response/query measurements pending |
| NFR-05 | Maintainability | Domain-separated Django apps, React feature modules, docs and automated tests | Source implemented; complete test/build and code review pending |
| NFR-06 | Compatibility | Responsive React client for common desktop/tablet/mobile browsers | Source implemented; browser/device matrix pending |

## Selected implementation requirements

| ID | Requirement | Primary modules | Current source status |
|---|---|---|---|
| REG-01 | Student self-registration matches an administrator-imported official roster | students, accounts | Implemented-Not-Tested |
| REG-02 | Mismatches and duplicate registrations remain restricted and auditable | students, audit | Implemented-Not-Tested |
| BED-01 | Each physical bed is an individual record | dormitories | Implemented-Not-Tested |
| PLACE-01 | Gender compatibility is mandatory | dormitories, placements | Implemented-Not-Tested |
| PLACE-02 | Batch/department matching is coordinator-configurable | placements | Implemented-Not-Tested |
| PLACE-03 | One active placement per bed/student-year | placements | Implemented-Not-Tested; PostgreSQL concurrency tests pending |
| PAY-01 | Receipt verification is a separate permission and record | clearance, accounts | Implemented-Not-Tested |
| CLR-01 | Proctor retains final property clearance decision | clearance | Implemented-Not-Tested |
| AUD-01 | Important operations are auditable | audit and domain services | Implemented-Not-Tested |
| UX-01 | Search, filters, sorting, pagination, notifications and CSV/print reports | reports, notifications, frontend | Implemented-Not-Tested |

## Outstanding university confirmations

Official roster format and identity activation procedure; block/room/bed inventory; official gender vocabulary and mapping; academic-year convention; enabled batch/department rules; student eligibility; authorized proctor assignments; transfer policy; property catalog and condition vocabulary; fee/receipt verification rules; clearance conditions; final approval authority; data retention and production backup policy. These items are not inferred or fabricated in the source implementation.


## Phase 3 — Milestone G: interface integration and refinement

| Requirement | Frontend integration status | Verification status |
|---|---|---|
| Role-specific navigation | Implemented in React for student, coordinator and proctor; administrator section controls retained | Source-level check only; browser navigation not run |
| Keyboard accessibility | Skip links, visible focus rings and explicit button semantics added/refined | Source-level check only; assistive technology review not run |
| Responsive layouts | Mobile wrapping/scroll behavior, touch targets, compact header, responsive reports and dialogs | CSS source updated; device/browser review not run |
| Loading/error/empty feedback | Existing feature-level states retained; shared text sizes and controls refined | API-dependent states not runtime-tested |
| Report printing | Print-safe report text/surfaces and hidden filters/actions | Browser print not run |
| Clearance slip printing | Existing dedicated A4 print layout retained | Browser print not run |
| Functional controls | Existing API-backed actions retained; navigation anchors point to actual view sections | Static link/control audit; browser journeys not run |

Milestone G does not change the authority boundaries or core API business rules established in prior milestones. The frontend is source-refined but not runtime-verified.
