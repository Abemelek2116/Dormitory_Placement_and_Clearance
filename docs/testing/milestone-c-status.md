# Phase 3 — Milestone C verification record

Date: 11 December 2026

## Source implementation scope

- Dormitory domain models: gender categories, official-roster gender mappings, blocks, rooms, individual beds, and proctor-to-block assignment history.
- Minimal placement occupancy models: academic years and active/historical bed assignments with PostgreSQL conditional unique constraints.
- Server-side visibility scoping for administrator, coordinator, and proctor read operations. Proctor list and detail queries are filtered to actively assigned blocks.
- Administrator APIs and React screens for creating, editing, deactivating/reactivating, and inspecting blocks, rooms and beds; configuring compatibility; and assigning proctors.
- Read-only coordinator/proctor summaries limited to authorized blocks.
- Derived occupancy queries; no mutable `is_occupied` bed column or stored room capacity counter.
- Gender compatibility resolution that fails closed for unmapped roster values.
- Historical-protection validation for deactivation and physical identity changes.
- Transactional proctor assignment and assignment-ending services.
- Proctor account lifecycle protection while active block assignments exist.
- Read-only Django admin inspection for dormitory domain records; domain mutations must pass through audited API services.
- Tests added for API role scope, direct room/bed detail IDOR attempts, create-room/bed behavior, inactive-parent validation, derived occupancy, proctor assignment, gender matching, historical physical identity protection, and partial-unique assignment constraints.

## Checks executed in the current build workspace

| Check | Result | Evidence / limitation |
|---|---|---|
| Python source compilation | Passed | `python -m compileall -q backend` completed with exit code 0 after the milestone edits. This checks syntax, not Django model/runtime behavior. |
| TypeScript/TSX syntax transpilation | Passed | Global TypeScript 5.8.3 transpiled 22 `.ts`/`.tsx` source files with zero syntax diagnostics. This is syntax-only, not full project typechecking. |
| Frontend JSON configuration | Passed | All frontend JSON files parsed successfully. |
| ZIP archive | Pending final packaging | Archive will be regenerated after this verification record. |
| Django dependency installation | Blocked | Package index could not be resolved from the build workspace. |
| Django system check | Blocked | `python manage.py check` reports `ModuleNotFoundError: No module named 'django'`. |
| Django migration generation | Not Run | Requires Django. New app migrations have not yet been generated in this workspace. |
| PostgreSQL migration/integrity tests | Not Run | No PostgreSQL client/server is available in this workspace. |
| Django API/unit tests | Not Run | Test cases are present but require Django/DRF and the PostgreSQL test database. |
| Frontend full typecheck | Blocked | `npm run typecheck` cannot resolve the `vite/client` and `node` type packages because `node_modules` has not been installed. |
| Frontend production build | Not Run | Vite and project dependencies are not installed in this workspace. |
| Browser/end-to-end tests | Not Run | No full application stack is running here. |

## Integrity design implemented in source

- One active assignment per bed, enforced with a conditional unique constraint.
- One active assignment per student per academic year, enforced with a conditional unique constraint.
- Room number unique within its parent block.
- Bed label unique within its parent room.
- Block code/name and gender-category code/name have case-insensitive database uniqueness constraints.
- Active proctor/block pair is unique; assignment history is retained when ended.
- A proctor with active block assignments cannot be demoted or deactivated through staff account management.
- A block with active placements or active proctor assignments cannot be deactivated.
- A room or bed with active occupancy cannot be deactivated.
- A room/bed's physical identity cannot be moved or renamed after placement history exists.
- Gender compatibility is derived from an active roster-value mapping and the intersection of room/block category settings; unmapped values fail closed.
- Category and mapping updates are serialized with database transactions so a concurrently changed compatibility configuration cannot be saved without revalidation.

These are source-level design and code assertions. They have not yet been proven by database execution in this workspace.

## Known limitations

- The automatic placement preview/commit engine is not part of this milestone. `AcademicYear` and `BedAssignment` are the minimal data foundation for occupancy and uniqueness constraints.
- The institution has not supplied its official gender vocabulary or compatibility policy. Configuration is empty by default; no real values are invented.
- Official block, room and bed identifiers have not been supplied.
- The university's academic-year convention and allocation labels remain unconfirmed.
- The administrator React screen uses paginated API results (up to 100 items per page); displayed statistics are scoped to the loaded page where explicitly labelled.
- Django migrations must be generated and run locally. Do not delete existing migration history if the developer computer already has migrations applied; inspect `python manage.py showmigrations` first.
- PostgreSQL 16.16 is suitable for local development; PostgreSQL 16 or newer is accepted by the project configuration.

No automated test is marked Passed because no Django tests or database tests were executed. Static syntax checks are not equivalent to runtime verification.
