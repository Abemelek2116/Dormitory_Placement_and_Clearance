# Phase 3 — Milestone D verification status

**Status:** Source-level checks partially completed. Django/DRF and PostgreSQL runtime verification is blocked in the current build workspace.

## Checks performed in this workspace

| Check | Result | Evidence / explanation |
|---|---|---|
| Python source compilation | Passed | `python -m compileall -q backend` completed successfully. This validates Python syntax only. |
| TypeScript/TSX source syntax | Passed | Global TypeScript 5.8.3 transpiled 24 `.ts`/`.tsx` source files with zero syntax diagnostics. The `vite-env.d.ts` declaration file was excluded from one-file transpilation. This is syntax validation, not project typechecking. |
| Python import-use scan | Passed | AST-based scan found no unused imports in backend Python source files. Ruff is not installed in this workspace. |
| Git whitespace check | Passed | `git diff --check` completed without errors for tracked changes. |
| Django system check | Blocked | Django is not installed in the workspace. |
| Django/DRF test suite | Not run | Django and Django REST Framework are unavailable. |
| PostgreSQL migrations | Not run | No PostgreSQL server/client is available here; migrations have not yet been generated. |
| PostgreSQL concurrency test | Not run | Must run against configured PostgreSQL, not assumed from source inspection. |
| Frontend typecheck/build | Blocked | `frontend/node_modules` is absent; no npm dependency installation has succeeded here. |
| Browser end-to-end tests | Not run | No running backend/database/frontend services in this workspace. |

## Tests added (not yet executed)

The source tree includes placement service tests for preview generation, eligibility rules, commit, manual placement, duplicate prevention, stale preview detection, transfer approval/rejection/rollback and PostgreSQL concurrency. API tests cover role restrictions and record scoping. Related tests cover active-placement protection when room allocation labels or official roster gender data are corrected.

All those tests remain **Not Run** until Django and PostgreSQL are configured on the development computer.

## Windows verification commands

From the repository root in Command Prompt:

```bat
scripts\bootstrap-windows.cmd
```

Configure `.env` and create the local PostgreSQL role/database following the root `README.md`. Then:

```bat
cd backend
..\.venv\Scripts\activate
python manage.py check
python manage.py makemigrations accounts students audit dormitories placements
python manage.py migrate
python manage.py test
```

In a second Command Prompt:

```bat
cd frontend
npm install
npm run typecheck
npm test
npm run build
```

Do not delete existing migration history if it has already been generated or applied. Inspect `python manage.py showmigrations` before making migration corrections.

## Known limitations

- Runtime correctness is not established until the Django test suite and PostgreSQL migrations pass.
- The concurrency test specifically requires PostgreSQL and must be executed there.
- The local workspace currently has no installed Django/DRF/psycopg packages or PostgreSQL service.
- `python manage.py check` is blocked with `ModuleNotFoundError: No module named 'django'`.
- Full frontend typechecking and production build were attempted and are blocked because local `vite/client` and `node` type definitions are missing (`frontend/node_modules` is empty).
- TypeScript source transpilation passed, but this does not replace full typechecking.
- University-specific gender values, room allocation labels, academic-year rules and transfer policy remain subject to university confirmation.
