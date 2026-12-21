# Phase 3 — Milestone F: Dashboards, reports and supporting improvements

**Status:** Source implementation added; runtime verification pending.

## Scope

Milestone F implements role-specific, database-derived dashboard payloads; role-scoped occupancy, placement and clearance reports; in-app notifications; search/filter/sort/pagination; CSV export; and report printing.

## Dashboard services

`apps.reports.services.dashboard_for_user()` selects a dashboard from the authenticated user's role. The administrator payload uses live counts for active student profiles, active blocks/rooms/beds, active assignments, available beds, active staff/proctors, pending registration requests, clearance states, recent audit events and roster import batches. The coordinator payload uses the selected/active academic year for placement totals, current placed-student gender distribution, pending transfers and placement runs; block occupancy is derived from active beds and assignments. The proctor payload first obtains `visible_blocks_for(user)` and scopes assignments, clearances, damage records and recent events to those assigned active blocks. The student payload loads only the linked StudentProfile, its active assignment, property totals and the student's own clearance and notification counts.

The source clearance statuses remain Submitted, On hold and Approved. The dashboard presents Not requested when the student has no `ClearanceRequest`; this is a presentation state and is not stored as a new database status.

## Report APIs

- `GET /api/v1/reports/occupancy/`: current active physical occupancy by blocks or rooms. Supports `level=blocks|rooms`, `block`, `search`, `ordering`, pagination and CSV export. It intentionally has no academic-year filter because current physical occupancy is not a historical annual assignment report.
- `GET /api/v1/reports/placements/`: assignment history filtered by academic year, status, block and search; supports stable allowlisted ordering, pagination and CSV export.
- `GET /api/v1/reports/clearance/`: clearance records filtered by academic year, status, block, search and submission date range; supports stable allowlisted ordering, pagination and CSV export.

Administrators and coordinators have campus-wide scope. Proctor querysets are filtered to current assigned active blocks before search, filtering, pagination or CSV export. Students receive 403 for staff reports.

List endpoints use DRF page-number pagination. The React workspace requests 20 rows per page; maximum server page size is 100. CSV exports are capped at 20,000 records, return UTF-8 BOM for spreadsheet compatibility, and neutralize text fields beginning with formula prefixes to mitigate CSV/spreadsheet formula injection. Sorting values are mapped through fixed allowlists; arbitrary ORM paths are never accepted from clients.

## Notifications

`Notification` is a per-user record with category, title, message, validated relative `target_path`, `read_at` and creation timestamp. API routes list a user's own notifications, return unread count, mark one own notification read, and mark all own notifications read. The list supports `unread=true|false` and text search. Placement/transfer, inventory and clearance services create notification records within their business transactions. The frontend provides unread count, a notification popover, mark-read/read-all controls and periodic count refresh.

## Frontend integration

`DashboardWorkspace` renders separate metric sets and relevant operational panels for all four roles. `ReportsWorkspace` supports occupancy level, search, status, academic-year, block and clearance date filters, allowlisted sorting, pagination, CSV export and print. `NotificationCenter` is included in the authenticated application header.

## Security and data behavior

No live dashboard figure or report total is hardcoded. Empty database tables return zero totals and empty result lists. Student dashboards and notifications use ownership filtering. Proctor dashboards and reports use assigned-block filtering. Detailed receipt verification history is not included in dashboard/report output.

## Dependencies and migration note

The notifications model adds a database table and index. Generate the migration locally after activating the environment and configuring PostgreSQL using `python manage.py makemigrations notifications`, then review it before `python manage.py migrate`. The reports app has no persistent models.

## Known limitations

Runtime dashboard/report API tests, PostgreSQL query/integrity checks, frontend full typecheck/build, browser workflows, CSV export execution, print validation and measured performance have not been run in the current workspace. These remain pending until the dependencies and database are available.
