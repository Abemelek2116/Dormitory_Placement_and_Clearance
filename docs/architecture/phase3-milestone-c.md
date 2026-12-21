# Phase 3 — Milestone C: Dormitory structure and individual beds

Date: 11 December 2026

## Scope added in source

- Added the `dormitories` Django app for gender categories, official-roster gender mappings, blocks, rooms, physical beds and block/proctor assignment history.
- Added the `placements` app with the minimum `AcademicYear` and `BedAssignment` records required to calculate occupancy from real assignment rows and enforce conditional uniqueness. The placement preview/commit service and transfer workflow remain in the next placement milestone.
- Added administrator CRUD endpoints for blocks, rooms, individual beds and compatibility settings.
- Added read-only block/room/bed endpoints for coordinators and proctors. A proctor's list and detail queries are scoped to active assigned blocks at queryset level.
- Added audited proctor-to-block assignment creation and assignment-ending operations.
- Added an active gender-category mapping from exact roster values to administrator-configured categories. An unmapped or inactive mapping fails closed.
- Added room-level compatibility overrides that can narrow, but cannot broaden, the parent block's configured categories. An empty room-level override inherits the block categories.
- Added derived room/block occupancy counts and bed occupied state using active `BedAssignment` records. No mutable `is_occupied` or room-capacity counter is stored on a bed/room.
- Added validation preventing deactivation of a block/room/bed when it would invalidate active placement or active proctor scope; physical room/bed identity changes are rejected after assignment history exists.
- Prevented a proctor account from being deactivated or demoted while active block assignments remain; added API regression tests for that guard.
- Made the Django admin views for dormitory records explicitly read-only so configuration changes must pass through audited APIs.
- Added React administrator screens for physical structure, compatibility mappings and proctor assignments, including edit dialogs for block, room and bed attributes, plus scoped coordinator/proctor block summaries.

## Model decisions

### Gender compatibility

- `GenderCategory` is a university-configured category, not an assumed list of values.
- `RosterGenderMapping` maps the literal official roster field value to an active category.
- `DormitoryBlock.compatible_gender_categories` is mandatory for positive compatibility; an empty set means no placement-compatible beds in that block.
- `Room.compatible_gender_categories` is an optional narrower set. If empty, the room inherits the block's categories. If populated, effective compatibility is the intersection of room and block categories.
- The placement eligibility helper in `services/gender_compatibility.py` rejects inactive physical records, unmapped roster values and non-compatible categories.

### Physical inventory and occupancy

- `DormitoryBlock` contains `Room` records; each `Room` contains individual `Bed` records.
- A bed's availability is calculated from active assignments. It is not stored as an independently editable field.
- `AcademicYear` and `BedAssignment` are introduced as the authoritative occupancy relationship. The full placement algorithm and assignment services are not yet included in Milestone C.
- PostgreSQL conditional unique constraints protect one active assignment per bed and one active assignment per student/academic year.
- Historical assignments use `RELEASED` or `CANCELLED` states with a release timestamp; the physical bed and its containing room/block use protective foreign keys.

### Proctor scope

- `BlockProctorAssignment` is time-bounded and historical; ending an assignment sets `is_active=False` and `ended_at` rather than deleting it.
- A proctor can be assigned to multiple blocks; a block may have multiple proctors.
- Only active proctor accounts can be assigned.
- Role changes/deactivation are blocked while a proctor has active block assignments.

## API endpoints added

| Method | Endpoint | Permission |
|---|---|---|
| GET/POST | `/api/v1/dormitories/blocks/` | Staff roles can read within scope; system administrator can create |
| GET/PATCH | `/api/v1/dormitories/blocks/{block_id}/` | Scoped read; system administrator update |
| GET/POST | `/api/v1/dormitories/rooms/` | Staff roles can read within scope; system administrator can create |
| GET/PATCH | `/api/v1/dormitories/rooms/{room_id}/` | Scoped read; system administrator update |
| GET/POST | `/api/v1/dormitories/beds/` | Staff roles can read within scope; system administrator can create |
| GET/PATCH | `/api/v1/dormitories/beds/{bed_id}/` | Scoped read; system administrator update |
| GET | `/api/v1/dormitories/gender-categories/` | Administrator/coordinator |
| POST | `/api/v1/dormitories/gender-categories/` | System administrator |
| PATCH | `/api/v1/dormitories/gender-categories/{category_id}/` | System administrator |
| GET/POST | `/api/v1/admin/roster-gender-mappings/` | System administrator |
| PATCH | `/api/v1/admin/roster-gender-mappings/{mapping_id}/` | System administrator |
| GET/POST | `/api/v1/admin/proctor-assignments/` | System administrator |
| POST | `/api/v1/admin/proctor-assignments/{assignment_id}/end/` | System administrator |

List endpoints support page-number pagination and a `page_size` parameter capped at 100. Block and room list endpoints also support a search query.

## API data behavior

- Block summaries expose active room count, active bed count, occupied bed count and available bed count.
- Room summaries expose active bed count, occupied bed count and available bed count.
- Bed summaries expose `is_occupied` and `active_assignment_count`, derived from active placement rows.
- No dashboard statistics or occupancy values are fabricated.

## University confirmation required

- Official roster gender values and their approved mappings.
- Exact dormitory block, room and bed identifiers.
- Which gender categories are compatible with each block and any narrower room policy.
- Whether batch/department labels should be configured for rooms and how those labels are applied.
- The institution's official academic-year naming/date convention.
- Which proctor(s) may be assigned to each block.

All labels used for development must be explicitly marked fictional demonstration data.

## What is not yet implemented

- Automatic placement preview and commit.
- Manual placement interface and service.
- Placement rule configuration for batch/department matching.
- Transfer requests and transactional transfer approval.
- Inventory issue/return and damage records.
- Receipt verification and clearance decisions.
- Final reports and complete role dashboards.

## Verification status

See `docs/testing/milestone-c-status.md`. Static Python compilation and TypeScript/TSX syntax transpilation were possible in the build workspace. Django/DRF packages could not be installed because the environment could not resolve the package index; PostgreSQL server/client tools are unavailable in this workspace. Migrations, Django checks/tests and frontend dependency-based typecheck/build are therefore not claimed as passed.
