# Phase 3 — Milestone G verification status

## Summary

Static source and interface-contract checks were executed in the current workspace. Full frontend installation/build, Django checks, PostgreSQL migrations and browser journeys remain blocked or not run.

## Checks executed in this workspace

| Check | Result | Evidence/notes |
|---|---|---|
| Python compilation | Passed | `python -m compileall -q backend`; all backend Python files compiled. |
| TypeScript/TSX syntax transpilation | Passed | Global TypeScript transpile API processed 30 `.ts`/`.tsx` files with no syntax diagnostics. This is syntax-only, not full semantic typechecking. |
| JSON configuration parsing | Passed | Four project JSON manifests/configuration files parsed successfully. |
| CSS delimiter balance | Passed | Basic parenthesis/brace balance check passed. This is not a full CSS parser/build. |
| In-app anchor targets | Passed | All 12 literal hash links in TSX source resolve to an element ID. |
| Dead-control scan | Passed | No empty `href="#"` or empty inline click handlers found. |
| Button type audit | Passed | 116 JSX button elements audited; all 116 explicitly declare `type`. |
| Git initialization | Passed | Local `.git` directory initialized and branch renamed to `main`; archive excludes `.git`. |

## Runtime checks not performed or blocked

| Check | Status | Reason |
|---|---|---|
| `npm install` | Blocked | Registry install timed out in this workspace. |
| Frontend lockfile generation | Blocked | Offline npm cache has no metadata for `@playwright/test`; no `package-lock.json` could be generated. |
| `npm run typecheck` | Not run | Full React/Vite/type packages are unavailable. Global TypeScript syntax transpilation does not replace semantic typechecking. |
| `npm test` | Not run | Vitest and application dependencies are unavailable. |
| `npm run build` | Not run | Vite and frontend dependencies are unavailable. |
| Django `manage.py check` | Not run | Django dependencies are not installed in this workspace. |
| PostgreSQL migrations | Not run | No PostgreSQL server is available in this workspace. |
| Django API/service tests | Not run | Backend dependencies and database are unavailable. |
| Browser / Playwright journeys | Not run | Frontend dependencies and browser test environment are unavailable. |
| Screen-reader and device accessibility review | Not run | Requires live browser and assistive technology/device review. |
| Report and clearance-slip printing | Not run | Requires browser print preview on the running application. |

## Required Windows verification

From the extracted project root, run the following after installing project requirements and configuring PostgreSQL:

```cmd
scripts\bootstrap-windows.cmd
```

Backend:

```cmd
cd backend
..\.venv\Scripts\activate
python manage.py check
python manage.py makemigrations
python manage.py migrate
python manage.py test
```

Frontend:

```cmd
cd frontend
npm install
npm run typecheck
npm test
npm run build
```

Then run the four role journeys and verify at common desktop, tablet and mobile widths. Test keyboard-only navigation, visible focus, skip links, notifications, report print preview and the approved clearance slip. Do not record Passed until each test is executed and its actual output is reviewed.

## Known limitation

The source archive does not contain a generated `frontend/package-lock.json`. Create it using `npm install` on a network-enabled development machine, inspect the install result, and commit it before handover.
