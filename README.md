# Adigrat University Dormitory Placement and Clearance Management System

A from-scratch, local-first implementation of the academic project **Web-Based Student Dormitory Placement and Clearance Management System for Adigrat University**.

## Project status

**Phase 4 — Testing (in progress).** Phase 3 source implementation milestones A–G are in place. The repository now includes the accounts/roster foundation (Milestone B), dormitory structure and individual beds (Milestone C), placement and transfer workflows (Milestone D), inventory and clearance source implementations (Milestone E), role-specific database-derived dashboards and scoped operational reports (Milestone F), and integrated role navigation, accessibility, responsive and print refinements (Milestone G). A structured test register is prepared with 107 Django test methods, 14 Vitest unit cases and 8 Playwright browser cases. Static Python and TypeScript syntax checks have been performed, but runtime suites are currently blocked by missing dependencies and PostgreSQL in this workspace; see `docs/testing/phase4-status.md`.

The clearance workflow retains the academic proposal's user-facing states: Submitted, On hold and Approved; absence of a request represents Not requested. Receipt verification requires the separate `clearance.verify_payment` permission. A system administrator can grant or revoke this permission for staff accounts through **Staff accounts**; a proctor role alone does not grant it. University-dependent payment and bed-release policies remain configurable, and an unconfirmed damage-payment policy blocks approval rather than assuming a rule.

This remains an incremental implementation. Django migrations for all local app models must be generated and run after configuring PostgreSQL. Automated Django tests, PostgreSQL integrity tests and the full React typecheck/build have not yet been executed in this workspace because the Python/Node dependencies and PostgreSQL server are not available here. Do not use the scaffold as an operational university system or import real student data without authorization.

## Architecture

- **Frontend:** React 19.3.1, TypeScript 7.0.2, Vite 8.4.2, React Router 8.5.4, TanStack Query 5.108.7 and Tailwind CSS 4.3.5.
- **Backend:** Python 3.13+, Django 5.2 LTS, Django REST Framework 3.18.3.
- **Database:** PostgreSQL 16 or newer is supported by the selected Django release; PostgreSQL 18.7 remains the architecture target. An existing PostgreSQL 16.16 installation is sufficient for this local project.
- **Roster file support:** `openpyxl` 3.1.5 for `.xlsx`; Python standard-library CSV parser for `.csv`.
- **Browser authentication:** Django session authentication with CSRF protection; no JWT/localStorage token scheme.
- **Architecture:** modular monolith backend, separate React client, and same-origin `/api` development proxy.
- **Dormitory domain:** `DormitoryBlock` → `Room` → individual `Bed`; proctor block assignments are time-bounded and historical.
- **Dormitory administration UI:** administrators can create and edit block, room and bed details, configure category compatibility, assign/end proctor scopes, and safely deactivate/reactivate records. Mutations are validated and audited by Django APIs.
- **Occupancy:** derived from active `BedAssignment` rows; no stored bed availability flag or independently edited room-capacity counter.
- **Gender compatibility:** official roster gender strings must map to an administrator-configured active `GenderCategory`; block categories are required for compatibility and room overrides can only narrow block categories.

Exact backend versions are pinned in `backend/requirements.txt`; frontend versions are pinned in `frontend/package.json`. The generated archive does not yet include `frontend/package-lock.json`: network access was unavailable when the lockfile was generated. Run `npm install` on the Windows development computer, verify the install, and commit the generated lockfile before relying on reproducible frontend installs.

### Initialize Git version control

The downloadable ZIP does not include a `.git` directory. From the extracted repository root, initialize version control once:

```bat
git init
git add .
git commit -m "Initial Adigrat dormitory system scaffold"
```

After the first successful `npm install`, include the generated `frontend/package-lock.json` in the next commit. Keep `.env`, local database dumps containing personal data, `node_modules`, `.venv`, and generated static/media files out of commits.

## Windows Command Prompt setup

Run these commands from the repository root in **Command Prompt (CMD)**.

### 1. Create the Python environment and install backend packages

```bat
py -3.13 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
```

### 2. Create your local environment file

```bat
copy .env.example .env
```

Open `.env` and replace `DJANGO_SECRET_KEY` and the PostgreSQL password in `DATABASE_URL` with local values. Do not commit `.env`.

### 3. Create the PostgreSQL role and database

Ensure your PostgreSQL service is running (PostgreSQL 16.16 is suitable), then execute these commands once. If you already created the role/database during Milestone A, do not create them again.

```bat
psql -U postgres -h 127.0.0.1 -p 5432 -c "CREATE ROLE adigrat_app WITH LOGIN PASSWORD 'change-me-local-only';"
psql -U postgres -h 127.0.0.1 -p 5432 -c "CREATE DATABASE adigrat_dormitory OWNER adigrat_app ENCODING 'UTF8';"
```

Use the same local password in `.env`. URL-encode any URL-special characters in `DATABASE_URL`.

### 4. Create migrations and migrate

The custom `accounts.User` model must be established in the first migration set. From `backend`:

```bat
cd backend
python manage.py check
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
```

The first `makemigrations` run generates initial migrations for the project apps, including the custom `accounts.User`, roster, dormitory, placement, inventory and clearance models. If you already generated and applied migrations during an earlier milestone, keep them; Django should create only missing migrations for the new models. Do not delete or rewrite migration history to fix an error; inspect `python manage.py showmigrations` first. The custom `accounts.User` model must be in the initial migration set before dependent models are migrated.

### 5. Start Django

In the first CMD window, from `backend`:

```bat
python manage.py runserver 127.0.0.1:8000
```

Useful local endpoints:

- Health: `http://127.0.0.1:8000/api/v1/health/`
- Django admin: `http://127.0.0.1:8000/admin/`

The initial superuser gets the `SYSTEM_ADMIN` role. Use it to sign into the React application.

### 6. Install and start React

Open a second CMD window and run:

```bat
cd /d C:\path\to\adigrat-dormitory-system\frontend
npm install
npm run dev
```

Open the URL printed by Vite (normally `http://127.0.0.1:5173`). The client communicates with Django through the Vite `/api` proxy.

### 7. Run checks

Backend:

```bat
cd /d C:\path\to\adigrat-dormitory-system\backend
..\.venv\Scripts\activate
python manage.py check
python manage.py test
```

Frontend:

```bat
cd /d C:\path\to\adigrat-dormitory-system\frontend
npm run typecheck
npm test
npm run build
```

## Milestone B workflows

### Create staff accounts

Sign in as a `SYSTEM_ADMIN`, open **Staff accounts**, and create coordinator/proctor/staff administrator accounts. Student accounts cannot be created through this endpoint; they must use roster-based registration.

### Import an official roster

1. Sign in as a system administrator.
2. Open **Roster import**.
3. Upload a CSV or `.xlsx` workbook.
4. Preview row-level validation results.
5. Explicitly commit valid rows.
6. Use **Official students** to search the imported roster. If an official value is wrong, an administrator can correct name, gender, department or batch with a mandatory explanation; the change is audited. Student ID is not editable through this ordinary correction screen.

Required fields are `student_id`, `full_name`, `gender`, `department`, and `batch`. Common header aliases are supported (for example, `Student ID`, `Student Name`, `Sex`, `Program`, and `Year`). For nonstandard headings, the API accepts a `column_mapping` JSON object mapping canonical field names to actual source headings.

Import limits: UTF-8 CSV or XLSX, maximum 10 MB and 10,000 nonblank data rows. Use text-formatted Excel student IDs to preserve leading zeros. The importer stores normalized roster fields and a SHA-256 file digest; it does not publish or retain the uploaded source file as a downloadable asset.

### Student self-registration

Students submit their ID, full name, gender value, department, batch and a self-chosen password. The five identity fields are compared against the official roster after trimming/case-normalizing text. A matching record creates an inactive student account and a pending administrator activation request. A mismatch creates a restricted exception and does not create an account or store the submitted password.

The public registration response/status page does not disclose whether submitted roster details matched while the request is under review. An administrator can activate or reject matching requests. An unmatched request can be corrected in the official-roster screen after confirmation from an authorized university source. The earlier exception is retained as superseded when a new matching registration is submitted; the student can then submit again using the corrected authoritative values.

A roster match is not proof of physical identity. Production account activation must use a university-approved identity confirmation mechanism. No such university mechanism has been provided or assumed.

### Change password

Authenticated users can change their password from the **Password** action in the application header. The endpoint checks the current password, runs Django password validators and retains the session securely. Email-based password reset is not configured because an approved email identity/recovery channel has not been supplied.

## Milestone C workflows

### Configure gender compatibility

1. Sign in as a system administrator.
2. Open **Dormitories → Gender compatibility**.
3. Create the gender categories only after confirming the university's official category vocabulary.
4. Map each exact official roster gender value to the approved category.
5. Create dormitory blocks and assign their compatible categories.
6. Optionally configure narrower room-level categories. Leaving the room override empty means it inherits the block categories.

An unmapped, inactive, or unrecognized roster value is not automatically considered compatible. The system fails closed; the placement engine uses this same compatibility helper.

### Manage blocks, rooms and beds

1. Open **Dormitories → Structure**.
2. Create a block using a university-approved identifier and name.
3. Create rooms under active blocks. Batch and department labels are optional configuration fields; they become strict matching requirements only when a coordinator enables the corresponding academic-year rule.
4. Create each physical bed as its own record. Do not enter a room capacity number in place of bed records.
5. Occupancy is derived from active assignments. The room/block summary counts active beds and active assignments; availability is calculated as active beds minus occupied beds.
6. Deactivation is rejected when active placements or active proctor assignments would be invalidated. Physical room/bed identifiers cannot be changed after placement history exists.

### Assign proctors to blocks

1. Create an active `PROCTOR` account in **Staff accounts**.
2. Open **Dormitories → Proctor assignments**.
3. Assign the proctor to a block.
4. End a prior assignment using **End assignment**. The record is retained with an end timestamp.
5. A proctor can only retrieve blocks/rooms/beds from active assigned-block assignments. Changing a URL or query parameter does not broaden the backend queryset.

### Role visibility

- System administrators can manage dormitory structure and assignments.
- Coordinators can read campus-wide block/room/bed configuration and occupancy and perform placement/transfer decisions.
- Proctors can read only assigned block data and their scoped placement roster.
- Students cannot read dormitory administration endpoints; their own active placement and transfer options are available through student-specific endpoints.

## Milestone D workflows

### Configure placement rules and preview automatic placement

1. The administrator creates an academic-year record under **Academic years**.
2. The coordinator selects that active academic year in **Placement workspace**.
3. The coordinator can independently enable/disable batch matching and department matching. Gender compatibility remains mandatory and cannot be switched off.
4. The coordinator generates a preview. The preview lists a suggested bed or an explicit reason why each student is unplaced/skipped. No bed is reserved or assigned by preview generation.
5. The coordinator reviews the paginated results and explicitly commits the run.
6. Commit rechecks current student, bed, gender-mapping and rule configuration in a database transaction. It may adjust suggestions if occupancy changed after preview; it rejects stale eligibility configuration and requires a new preview.

The algorithm is deterministic first-fit: students are processed by official student ID and beds by block code, room number and bed label. There are no invented student priorities or quotas.

### Manual placement

The coordinator searches eligible students, selects a compatible available physical bed and submits the operation. Manual placement uses the same server-side validation and database uniqueness constraints as automatic placement.

### Student room transfer

1. A student opens **My room** and requests currently compatible available destination beds for their active academic-year placement.
2. The student submits a reason and selects a destination.
3. The coordinator reviews pending requests.
4. Approval revalidates the target and atomically releases the old placement and creates the new one. Rejection requires a reason.
5. Previous assignments and transfer decisions remain in history.

## Milestone D API endpoints

| Method | Endpoint | Permission |
|---|---|---|
| GET/POST | `/api/v1/placements/academic-years/` | Admin/coordinator read; admin create |
| GET/PATCH | `/api/v1/placements/rules/{academic_year_id}/` | Admin/coordinator read; coordinator update |
| GET | `/api/v1/placements/eligible-students/` | Admin/coordinator |
| GET | `/api/v1/placements/eligible-beds/` | Admin/coordinator |
| POST | `/api/v1/placements/previews/` | Coordinator |
| GET | `/api/v1/placements/runs/` | Admin/coordinator |
| GET | `/api/v1/placements/runs/{run_id}/` | Admin/coordinator |
| GET | `/api/v1/placements/runs/{run_id}/results/` | Admin/coordinator |
| POST | `/api/v1/placements/runs/{run_id}/commit/` | Coordinator |
| POST | `/api/v1/placements/manual/` | Coordinator |
| GET | `/api/v1/placements/assignments/` | Admin/coordinator; proctor restricted to assigned blocks |
| GET | `/api/v1/placements/my/` | Student, own active placement only |
| GET | `/api/v1/placements/transfer-options/` | Student, own currently compatible destination options |
| GET/POST | `/api/v1/transfers/` | Admin/coordinator read; student own read/create |
| POST | `/api/v1/transfers/{transfer_id}/decision/` | Coordinator |

Placement and transfer list endpoints use page-number pagination. Candidate and run-result endpoints support search/filter parameters. See `docs/architecture/phase3-milestone-d.md` for the full service and transaction design.

## Milestone C API endpoints

| Method | Endpoint | Permission |
|---|---|---|
| GET/POST | `/api/v1/dormitories/blocks/` | Scoped staff read; system administrator create |
| GET/PATCH | `/api/v1/dormitories/blocks/{block_id}/` | Scoped read; system administrator update |
| GET/POST | `/api/v1/dormitories/rooms/` | Scoped staff read; system administrator create |
| GET/PATCH | `/api/v1/dormitories/rooms/{room_id}/` | Scoped read; system administrator update |
| GET/POST | `/api/v1/dormitories/beds/` | Scoped staff read; system administrator create |
| GET/PATCH | `/api/v1/dormitories/beds/{bed_id}/` | Scoped read; system administrator update |
| GET | `/api/v1/dormitories/gender-categories/` | System administrator/coordinator |
| POST/PATCH | `/api/v1/dormitories/gender-categories/` and `/{id}/` | System administrator |
| GET/POST/PATCH | `/api/v1/admin/roster-gender-mappings/` | System administrator |
| GET/POST | `/api/v1/admin/proctor-assignments/` | System administrator |
| POST | `/api/v1/admin/proctor-assignments/{id}/end/` | System administrator |

List APIs use page-number pagination; `page_size` is capped at 100. Block and room lists accept an optional `search` term. The React management screen provides page navigation for the paginated structures.

## Milestone B API endpoints

| Method | Endpoint | Purpose / permission |
|---|---|---|
| GET | `/api/v1/auth/csrf/` | Public CSRF bootstrap |
| POST | `/api/v1/auth/login/` | CSRF-protected, throttled login |
| POST | `/api/v1/auth/logout/` | Authenticated logout |
| GET | `/api/v1/auth/me/` | Current account |
| POST | `/api/v1/auth/password/change/` | Authenticated password change |
| POST | `/api/v1/registration/` | CSRF-protected, throttled student registration |
| GET | `/api/v1/registration/status/{reference}/` | Registration status via UUID reference |
| GET/PATCH | `/api/v1/students/me/` | Own linked student profile; official fields read-only |
| GET/POST | `/api/v1/admin/staff/` | System administrator staff account management |
| PATCH/POST | `/api/v1/admin/staff/{user_id}/` | Update/deactivate staff account |
| GET/POST | `/api/v1/admin/roster-imports/` | List imports / preview new upload |
| GET | `/api/v1/admin/roster-imports/{batch_id}/` | Preview import batch |
| POST | `/api/v1/admin/roster-imports/{batch_id}/commit/` | Commit validated rows |
| GET | `/api/v1/admin/registration-requests/` | Review requests/exceptions |
| GET | `/api/v1/admin/official-students/?search=...` | Search official roster (paginated) |
| PATCH | `/api/v1/admin/official-students/{record_id}/` | Correct roster fields with mandatory reason and audit |
| POST | `/api/v1/admin/registration-requests/{request_id}/decision/` | Activate/reject request |
| GET | `/api/v1/admin/audit/` | Recent audit activity, system administrator only |


## Milestone E workflows

### Configure property types and clearance policy

1. Sign in as a system administrator and open **Inventory & clearance**.
2. Create property types approved for the demonstration or later confirmed by the university. Each item has a code, name, description and `must_return` setting.
3. Select the academic year and configure whether returnable items must be returned or formally recorded missing.
4. Configure the damage/missing receipt rule only when the university has confirmed it. `Not confirmed by university` remains a real unconfirmed state; damage/missing findings block approval while this setting is null.
5. Configure whether an approved clearance releases its bed only after that university policy is confirmed. A null setting does not automatically release a bed.

### Issue and return property

1. A proctor opens **Inventory and clearance** in their assigned-block workspace.
2. Select an active placement, an active property type, quantity and issue-time condition.
3. When property is returned, record the return quantity and condition. Partial returns create separate immutable return events; returns cannot exceed the issued quantity.
4. Record damaged or missing findings with quantity and explanatory remarks. A `DAMAGED` finding must be supported by property already recorded as returned (record the return with its damaged condition first); a `MISSING` finding applies to property still outstanding. Proctor actions are limited to actively assigned blocks.
5. Item issue, return and damage records are append-only; corrections should be new documented events or authorized follow-up records rather than overwriting historical data.

### Verify a receipt separately

1. A system administrator grants `Can verify receipt references for dormitory clearance` through **Staff accounts → Grant verifier** for the approved staff member. The permission can be revoked from the same screen.
2. An authorized verifier opens **Receipt verification** (or the proctor workspace tab when that proctor separately holds the permission).
3. Select one or more unresolved damage/missing findings belonging to the same clearance and enter the receipt reference, outcome and remarks.
4. A `VERIFIED` record covers only the selected finding records. A `REJECTED` record does not satisfy the policy.
5. Receipt verification never approves the clearance. The responsible block proctor still inspects property and makes the final decision.

### Student property history

1. The student portal reads `/api/v1/inventory/issues/` through the authenticated student-scoped queryset; students receive only issue records attached to their own placements.
2. The student sees the item, issue location/year, quantity, returned quantity, issue condition and the `must_return_at_issue` snapshot. A remaining quantity is labelled outstanding only when return was required at issue time; otherwise the item is labelled `No return required`.
3. Return requirements shown to a student are the policy captured at the time the item was issued, not a mutable catalog value that may have changed later.

### Student clearance request and proctor decision

1. A student with an active placement selects its academic year and submits a clearance request from **Your clearance status**.
2. The request enters `SUBMITTED` and appears in the proctor queue for the assigned block.
3. The proctor records a completed property inspection after the latest submission. If the request is placed on hold, the student sees the remarks and may resubmit; a fresh inspection is required after resubmission.
4. The proctor approves only when the current inspection, applicable return requirements and configured payment requirements are satisfied. Otherwise the request is placed on hold with a reason.
5. The student can request the printable slip only after status is `APPROVED`. The slip includes the student, block, room, bed, approver, date and unique reference.

### Important policy behavior

- The system does not calculate fees or connect to a bank/payment gateway.
- Entering a receipt reference is not itself verification.
- `payment_verification_required_for_damage_or_missing = null` means the university has not confirmed the policy and blocks approval when damage/missing findings exist.
- `release_bed_on_approval = null` means the university has not confirmed whether approval releases the physical bed; the system does not release it implicitly.
- A clearance slip is available only to the student or authorized staff who can access that clearance record.
- Detailed receipt references and verifier remarks are returned only to users with the separate receipt-verification permission; other users retain their role-scoped clearance view without those financial details.

## Milestone E API endpoints

| Method | Endpoint | Permission |
|---|---|---|
| GET/POST | `/api/v1/inventory/item-types/` | Admin read/create; staff read active types |
| PATCH | `/api/v1/inventory/item-types/{item_id}/` | System administrator |
| GET/POST | `/api/v1/inventory/issues/` | Scoped read; assigned proctor create |
| GET/POST | `/api/v1/inventory/returns/` | Scoped read; assigned proctor create |
| GET/POST | `/api/v1/inventory/damages/` | Scoped read; assigned proctor create |
| GET/POST | `/api/v1/clearance/requests/` | Scoped read; student own create/resubmit |
| GET | `/api/v1/clearance/requests/{clearance_id}/` | Authorized record scope |
| POST | `/api/v1/clearance/requests/{clearance_id}/inspection/` | Assigned proctor |
| POST | `/api/v1/clearance/requests/{clearance_id}/decision/` | Assigned proctor |
| GET | `/api/v1/clearance/requests/{clearance_id}/slip/` | Authorized scope; approved only |
| GET/POST | `/api/v1/clearance/payment-verifications/` | Separate `clearance.verify_payment` permission |
| GET/PATCH | `/api/v1/clearance/policies/{academic_year_id}/` | Staff read; system administrator update |
| POST | `/api/v1/admin/staff/{user_id}/` | System administrator; action `set_payment_verification` grants/revokes verifier permission |


## Milestone F dashboards, reports and notifications

### Role dashboards

The authenticated `/api/v1/dashboard/` endpoint returns a role-specific payload using database queries; it does not use hardcoded sample totals.

- **System administrator:** active students, blocks, rooms, physical beds, occupied/available beds, active staff/proctors, pending registration reviews, clearance states, recent audit events and recent roster imports.
- **Coordinator:** academic-year placement totals, students awaiting placement, latest committed run's unplaced total, current available beds, current placed-student gender distribution, pending transfers, block occupancy and recent placement runs. An active academic year is required for year-specific placement progress.
- **Proctor:** assigned blocks and students only, scoped clearance totals and events, outstanding return quantities and damage/missing records in assigned blocks.
- **Student:** own verified profile, current placement, own issued-item and return totals, own clearance status, and unread notification count. When no clearance request exists, the dashboard presents `Not requested`; this is a display state and not an additional database clearance status.

### Operational reports

| Method | Endpoint | Main filters / scope |
|---|---|---|
| GET | `/api/v1/reports/occupancy/` | `level=blocks|rooms`, `block`, `search`, `ordering`; admins/coordinators campus-wide, proctors assigned blocks only |
| GET | `/api/v1/reports/placements/` | `academic_year`, `status`, `block`, `search`, `ordering`; proctors assigned blocks only |
| GET | `/api/v1/reports/clearance/` | `academic_year`, `status`, `block`, `search`, `from_date`, `to_date`, `ordering`; proctors assigned blocks only |

All report list endpoints are paginated. The default page size is 25 and clients may request up to 100. The React report workspace requests 20 rows per page. CSV export uses `format=csv`, respects the same role scope and filters, and is capped at 20,000 records. CSV text beginning with spreadsheet-formula characters is neutralized. Physical occupancy is a current view of active bed assignments, so the occupancy report deliberately does not offer an academic-year filter.

Sorting uses a fixed server-side allowlist; clients cannot submit arbitrary ORM field paths. Search and filters are applied before pagination and export. The print action prints the selected report table using a report-only print stylesheet.

### In-app notifications

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/notifications/` | Current user's notification list; supports `unread=true|false` and `search` |
| GET | `/api/v1/notifications/unread-count/` | Current user's unread count |
| POST | `/api/v1/notifications/{notification_id}/read/` | Mark one of the current user's notifications read |
| POST | `/api/v1/notifications/read-all/` | Mark all current user's unread notifications read |

Notifications are delivered for placement outcomes, transfer activity, inventory changes, clearance submission and clearance decisions. Each notification belongs to one user. Related links are restricted to relative application paths. The frontend refreshes unread count periodically and offers mark-read/read-all actions.

### Report and notification security

- Students cannot access staff operational reports.
- Proctor report querysets are filtered to currently assigned active blocks before search, filters, pagination or CSV export.
- Students can see only their own notifications; record IDs cannot be used to mark another user's notification read.
- Academic-year labels are readable by proctors for report filters, but only administrators may create academic years and only coordinators may run placement.
- Reports use database aggregates and querysets; empty database tables correctly produce empty results/zero totals rather than demonstration figures.

## Repository layout

```text
adigrat-dormitory-system/
├── backend/       Django project and domain apps
├── frontend/      React/TypeScript application
├── docs/          Requirements, architecture, workflows and testing records
├── scripts/       Windows helper scripts and local database SQL
├── .env.example   Environment-variable template (no secrets)
└── README.md
```

## Security notes

- Four roles exist in the custom user model: `SYSTEM_ADMIN`, `COORDINATOR`, `PROCTOR`, `STUDENT`.
- Staff creation endpoints reject the student role.
- The Django admin user and official roster records are read-only through the admin site; account lifecycle and roster operations pass through application workflows.
- Public login and registration POST requests are CSRF-protected and throttled.
- Protected API operations use Django session authentication and server-side permission classes.
- Registration requests never store raw passwords. A password hash is saved only when a roster match creates an inactive account.
- Audit events are append-only and record sensitive account/roster actions without storing password contents.
- `.env` must not be committed; real student data requires explicit university authorization.

## Verification honesty

The current build workspace has no installed Django/DRF runtime and no PostgreSQL server/client, and frontend packages are not installed in `frontend/node_modules`. Python source compilation has passed. Django migrations/tests, PostgreSQL integrity/concurrency checks, complete frontend typechecking, Vite production build and browser tests remain unverified until the application is set up on the development computer. Never treat syntax checks as evidence that runtime workflows pass.

## Milestone E integrity and audit notes

- Each issue record snapshots `must_return_at_issue`; later catalog policy changes cannot rewrite previously issued property obligations.
- A clearance inspection stores a JSON-safe snapshot of issued quantities, returns, missing/damaged findings and conditions. If inventory changes after inspection, approval is blocked until a fresh inspection is recorded.
- Placement, clearance, and inventory transactions use a consistent placement → clearance → issue-record lock order where those records participate. Approval locks the academic-year policy row before validating and uses the same values for the decision and its audit snapshot.
- Inventory issue, return and damage operations are blocked after clearance approval. Django-admin inventory and clearance records are read-only so operators must use the audited application services.
- End-of-year clearance remains available for an existing active placement even after the academic year has been closed for new placement runs.
- Students can view only their own issued-property records. The student view shows the issue-time return-policy snapshot; changing the current catalog does not rewrite the original issue obligation.
- Item catalog creation/updates and clearance policy changes are audited. Policy updates record before/after values; approval events preserve the exact policy snapshot used.

See:

- `docs/architecture/phase3-milestone-e.md`
- `docs/testing/phase3-milestone-e-status.md`
- `docs/architecture/phase3-milestone-f.md`
- `docs/testing/phase3-milestone-f-status.md`
- `docs/architecture/phase3-milestone-b.md`
- `docs/architecture/phase3-milestone-c.md`
- `docs/architecture/phase3-milestone-d.md`
- `docs/testing/foundation-status.md`
- `docs/testing/milestone-b-status.md`
- `docs/testing/milestone-c-status.md`
- `docs/testing/phase3-milestone-d-status.md`
- `docs/testing/phase3-milestone-e-status.md`
- `docs/testing/test-strategy.md`


## Milestone G — interface integration and refinement

The four role workspaces now include purpose-specific quick navigation:

- Students can jump to their overview, placement, issued property, transfer requests and clearance.
- Coordinators can jump to overview, dormitory availability, placement/transfers, reports and receipt verification where the separate permission is granted.
- Proctors can jump to overview, assigned blocks, inventory/clearance operations and scoped reports.
- Administrators retain the dedicated administrative section navigation, with active-state semantics exposed to assistive technology.

Accessibility and responsive refinements include skip-to-content links, visible keyboard focus, reduced-motion support, touch-friendly navigation controls, mobile-safe tables/popovers, larger dense field/table text, and refined report printing. Report printing excludes filters/actions and uses print-safe text and surfaces. Clearance slips retain their dedicated A4 print layout.

These are frontend source changes. They have not yet been confirmed through a complete browser session on the user's Windows machine. `npm install` did not complete in this workspace and `frontend/package-lock.json` could not be generated offline; create and verify it on the development machine.

### Phase 3 Milestone G verification record

See `docs/testing/phase3-milestone-g-status.md` for executed static checks and outstanding runtime checks. The current source gate is not a final acceptance decision: Django migrations, automated tests, React semantic typecheck/build, and browser journeys still need to be run with the project's dependencies and PostgreSQL database installed.


## Phase 4 — testing (in progress)

The automated test register currently covers 107 Django test methods across 15 modules, 14 Vitest unit cases, and 8 Playwright public-interface cases. There are also 13 manual system, security and concurrency acceptance journeys. These are declared tests, not passed results.

Executed source checks: Python compilation for the backend, TypeScript/TSX syntax transpilation for 37 files, JSON configuration parsing, basic CSS delimiter checks, and static navigation/button checks. No runtime test is currently reported as passed. Django and PostgreSQL tests, Vitest, the Playwright runner, semantic TypeScript checking and the Vite build require dependencies that are not installed in this workspace.

Read `docs/testing/phase4-test-register.md` for the test inventory and expected results, and `docs/testing/phase4-status.md` for command outcomes and blockers. After configuring the local PostgreSQL database and installing both dependency sets, run `python manage.py test`, `npm run typecheck`, `npm test`, `npm run test:e2e`, and `npm run build`. Keep the resulting command output and mark tests Passed only after actual execution.
