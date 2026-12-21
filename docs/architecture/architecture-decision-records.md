# Architecture decision records

## ADR-001: Separate React frontend and Django REST API

- Status: Accepted for implementation.
- Decision: React + TypeScript + Vite communicates with Django REST Framework over JSON endpoints.
- Reason: React is a confirmed requirement; the API boundary keeps the frontend separate from domain logic.
- Consequences: Frontend/backend run as separate development processes; API contracts and session/CSRF behavior must be tested.

## ADR-002: Modular monolith

- Status: Accepted for implementation.
- Decision: One Django project, one PostgreSQL database and domain-focused Django apps.
- Reason: Appropriate for the academic schedule and intermediate maintainability; avoids microservice deployment complexity.

## ADR-003: Django session authentication

- Status: Accepted for browser application.
- Decision: DRF SessionAuthentication with CSRF protection and same-origin `/api` proxy in Vite.
- Reason: Browser-based university system; avoids browser-stored JWTs and cross-origin token complexity.
- Consequences: Unsafe requests must include CSRF token; session cookie is HTTP-only.

## ADR-004: Custom user model established before feature migrations

- Status: Accepted.
- Decision: `accounts.User` uses a UUID primary key and explicit application role choices.
- Reason: The project needs stable identifiers and four roles; custom user models are difficult to introduce after other migrations.
- Consequences: Generate and commit the accounts initial migration before other domain migrations.

## ADR-005: PostgreSQL conditional uniqueness for active placements

- Status: Accepted for database design.
- Decision: Enforce one active assignment per bed and one active assignment per student/academic-year using partial unique constraints.
- Reason: Availability checks alone cannot prevent concurrent allocation races.
- Consequences: Placement and transfer services must execute in transactions and handle uniqueness violations.
