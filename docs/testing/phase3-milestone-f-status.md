# Phase 3 — Milestone F verification report

**Date:** 11 December 2026

**Overall status:** Implemented-Not-Tested. Source checks below are not substitutes for runtime integration testing.

## Source features added

- Four role-specific dashboard payloads using database queries.
- Student own-placement, own-clearance, own-inventory totals and unread count.
- Coordinator placement/occupancy/gender/transfer/run metrics.
- Proctor dashboard restricted to currently assigned active blocks.
- Administrator campus summary, clearance status, recent audit activity and import history.
- Occupancy reports by block or room, placement reports, and clearance reports.
- Search, filters, allowlisted sorting, database pagination and CSV exports.
- Report-only print stylesheet and print action.
- Per-user in-app notifications, unread badge, mark-read and read-all.
- Notification creation from placement, transfer, inventory and clearance services.
- CSV formula-prefix neutralization and a 20,000-row export cap.

## Checks performed in the current workspace

| Check | Result | Evidence / limitation |
|---|---|---|
| Python compilation | Passed | `python -m compileall -q backend` checked 128 Python files without syntax errors. |
| TypeScript/TSX syntax transpilation | Passed | Global TypeScript `transpileModule` checked 30 `.ts`/`.tsx` files; zero syntax diagnostics. This is not a semantic typecheck. |
| JSON configuration parsing | Passed | All 4 project `.json` files were parsed successfully. |
| Django system check | Blocked | Django/DRF runtime packages are not installed in this workspace. |
| Django report/notification tests | Not Run | Test files added/extended; tests require configured Django and PostgreSQL. |
| PostgreSQL migrations and query execution | Not Run | No PostgreSQL server/client is available in this workspace. |
| React typecheck | Blocked | Frontend package installation is unavailable; `vite/client` types are not installed. |
| Vite production build | Not Run | Frontend dependencies are missing. |
| Browser end-to-end test | Not Run | No running app/browser session is connected to this workspace. |
| CSV export / print execution | Not Run | API/runtime and browser execution pending. |

## Tests added or extended

- Reports: student access denied for occupancy/placement/clearance; invalid block UUID; invalid occupancy level; invalid sort field; unknown academic year; authentication requirement; CSV formula neutralization; proctor academic-year filter access.
- Notifications: per-user list isolation; own notification marking; cross-user marking denied; unread filtering; read-all scoped to current user.

## Required Windows verification

From `backend` after activating `.venv` and configuring PostgreSQL:

```cmd
python manage.py check
python manage.py makemigrations notifications
python manage.py migrate
python manage.py test apps.reports apps.notifications
python manage.py test
```

From `frontend` after `npm install`:

```cmd
npm run typecheck
npm test
npm run build
```

Then manually test all four dashboards, reports, proctor block scoping, CSV export, print preview, and notification actions. Record actual test results; do not change Not Run/Blocked to Passed without execution.
