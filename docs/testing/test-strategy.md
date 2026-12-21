# Test strategy

## Foundation milestone

- Django system check.
- Health API checks application and live PostgreSQL connectivity.
- CSRF bootstrap returns a token and sets the CSRF cookie.
- Settings contract asserts the configured custom user model, session authentication and PostgreSQL engine.
- Frontend health API tests success, degraded database response and network failure.
- Frontend TypeScript check and production build.

## Core application coverage planned

- Registration and roster matching.
- Staff and role management.
- Dormitory blocks, rooms, beds and proctor scope.
- Placement eligibility, preview, commit and concurrency.
- Transfer atomicity and history.
- Inventory issue, partial return, damage and missing items.
- Receipt verification permissions and clearance gates.
- Reports, filters and pagination.
- End-to-end journeys for all four roles.

Test results must be recorded only after the commands/tests actually run. The foundation tests in this repository are planned but have not yet been executed in this workspace.
