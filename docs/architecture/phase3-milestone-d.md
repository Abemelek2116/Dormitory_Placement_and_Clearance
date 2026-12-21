# Phase 3 — Milestone D: Placement and room transfers

**Status:** Source implementation added; runtime verification pending.

## Scope delivered

This milestone adds the coordinator's automatic/manual placement workflows and student room-transfer requests to the Django REST API and React application. It builds on the existing `AcademicYear`, individual `Bed`, roster-verification, gender compatibility, and `BedAssignment` foundations.

### Placement rules

- Gender compatibility is mandatory and fails closed when an official roster gender value has no active administrator-approved mapping.
- A room's effective gender compatibility is the intersection of its block categories and any explicit room override. An empty override inherits the block; a configured override whose categories are inactive does not broaden compatibility.
- Batch and department matching are independent coordinator-controlled switches, scoped to an academic year. When enabled, each requires a non-empty exact normalized match between the official student value and room allocation label; missing values fail closed.
- Students must have an active `STUDENT` account and an official student profile. A student already actively placed in the selected academic year is skipped/rejected.
- Only active beds in active rooms and blocks are candidates.
- The algorithm is deterministic first-fit: students are ordered by official student ID; beds are ordered by block code, room number and bed label. No undocumented ranking or priority is added.

### Preview and commit

`create_placement_preview` saves a `PlacementRun` and one `PlacementResult` per student. It records suggested beds and explanatory codes/reasons, but does not reserve beds or create assignments.

The preview includes a configuration snapshot covering enabled matching rules, active gender mappings, effective bed compatibility, bed and room ordering labels, room matching labels, and the candidate student eligibility fields. A change to this snapshot invalidates the preview and requires a new one.

At commit, the service rechecks the academic year, locks the run and academic-year row, then locks candidate student, bed, and placement-rule rows in a consistent order. It re-evaluates every result and commits assignments in one transaction. A concurrent integrity conflict rolls back the complete commit. Occupancy changes after preview are re-evaluated; the preview does not reserve a bed.

### Manual placement

Manual placement uses the same eligibility and availability service as automatic placement. It validates student status, active year, active bed/room/block, gender compatibility and enabled batch/department matching. PostgreSQL conditional unique constraints remain the final protection against duplicate active assignments.

### Transfers

Students can request a transfer only from their own active placement and may select from currently available, compatible destinations. Only the coordinator can approve or reject a request. Rejection requires a reason. Approval revalidates the destination, releases the old assignment and creates the new active assignment in one transaction. Both assignment records and the transfer decision remain as history; a failure rolls back the old assignment release.

### Cross-operation locking

Automatic commit, manual placement, transfer submission/decision, and placement-rule updates serialize on the academic-year row before changing relevant assignments/rules. The database still enforces:

- One active assignment per physical bed across all academic years.
- One active assignment per student per academic year.
- One pending transfer per student per academic year.

The year lock reduces concurrent writes within one academic year, which is acceptable for the expected coordinator workload and simplifies safe policy changes. Critical mutation services also lock the active roster-gender mapping and category rows in a consistent mapping-then-category order before evaluating compatibility. Database constraints remain necessary as the final invariant protection.

## API surface

All endpoints are under `/api/v1/` and require Django session authentication except public auth endpoints elsewhere.

| Method | Endpoint | Authorization |
|---|---|---|
| GET/POST | `placements/academic-years/` | Admin/coordinator read; admin create |
| GET/PATCH | `placements/rules/{academic_year_id}/` | Admin/coordinator read; coordinator update |
| GET | `placements/eligible-students/` | Admin/coordinator |
| GET | `placements/eligible-beds/` | Admin/coordinator |
| POST | `placements/previews/` | Coordinator |
| GET | `placements/runs/` | Admin/coordinator |
| GET | `placements/runs/{run_id}/` | Admin/coordinator |
| GET | `placements/runs/{run_id}/results/` | Admin/coordinator |
| POST | `placements/runs/{run_id}/commit/` | Coordinator |
| POST | `placements/manual/` | Coordinator |
| GET | `placements/assignments/` | Admin/coordinator; proctors limited to assigned blocks |
| GET | `placements/my/` | Student, own active assignment only |
| GET | `placements/transfer-options/` | Student, own compatible available beds |
| GET/POST | `transfers/` | Admin/coordinator read; student own read/create |
| POST | `transfers/{transfer_id}/decision/` | Coordinator |

List endpoints use page-number pagination. Eligible-student search accepts student ID, name or department. Placement-result search accepts student ID, name or reason.

## Frontend

- Coordinator workspace: academic-year selection, matching-rule controls, automatic preview/commit, paginated result review, eligible-student search, compatible bed selection, manual assignment, and pending transfer decisions.
- Student workspace: own active placement, own transfer history, currently eligible destination choices and transfer submission.
- Administrator workspace: academic-year creation and listing.

## Related regression coverage added

- Preview suggests unique beds without reservation.
- Mandatory gender compatibility and unresolved mapping behavior.
- Batch/department matching, including fail-closed handling of missing official values or room labels.
- Commit revalidation, stale settings and stale student roster.
- Deterministic bed-order change invalidates a prior preview.
- API authorization keeps transfer decisions restricted to the coordinator role.
- Manual placement and duplicate active assignment checks.
- Physical bed uniqueness across academic years.
- Placement-rule changes cannot invalidate existing assignments.
- Transfer approval/rejection and rollback when new assignment creation fails.
- Concurrent manual assignment test designed for PostgreSQL.
- API permission tests for coordinator-only operations, student ownership, proctor block scope, and transfer request access.

## Not included in this milestone

Inventory, property return/damage, receipt verification, clearance requests/decisions, final clearance slips, and final dashboards/reports are subsequent implementation work. No test results are claimed by this design note; see `docs/testing/phase3-milestone-d-status.md`.
