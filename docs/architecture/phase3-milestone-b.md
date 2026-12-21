# Phase 3 — Milestone B: Accounts, roles and roster verification

## Scope implemented in source

- Custom Django user model with four roles: `SYSTEM_ADMIN`, `COORDINATOR`, `PROCTOR`, `STUDENT`.
- Session login/logout/current-user API and CSRF-protected login/registration POST requests.
- System-administrator-only staff account list/create/update/deactivate APIs and matching React controls. The staff endpoint cannot create student accounts.
- Official student roster records imported from CSV or XLSX.
- Preview-first imports: no official student records are created until an administrator commits a preview.
- Required normalized roster fields: `student_id`, `full_name`, `gender`, `department`, `batch`.
- Optional column mapping allows the administrator to map noncanonical header names to those required fields.
- File constraints: CSV/XLSX, UTF-8 CSV, up to 10 MB and 10,000 nonblank rows.
- Row-level validation for required values, field lengths, duplicates within an upload, and IDs already in the official roster.
- Student self-registration compares the submitted student ID, name, gender, department and batch with the official roster.
- Authorized administrators can search and correct official roster fields using a required correction reason; student ID remains immutable in this correction workflow. Each correction records before/after values and its reason in the append-only audit log.
- Matching registrations create an inactive student account with a Django password hash and a student profile. A system administrator must activate it.
- Unmatched or conflicting requests create restricted exception records; those requests do not create a user and do not store the submitted password. If the official roster is subsequently corrected, a new matching submission supersedes the earlier exception while preserving its history.
- Public status responses do not reveal whether the roster identity fields matched while a request remains under review.
- Append-only audit events cover login/logout, staff account changes, roster preview/commit, official-record corrections and registration submissions/decisions.

## Important data-protection decisions

- Imported official values remain authoritative; students cannot update them through the self-profile endpoint.
- Student IDs are trimmed and normalized to uppercase for matching. The university must confirm that case-insensitive identifier comparison is appropriate for its official identifier scheme.
- The public registration response is generic. Registration references are UUID bearer references and should be kept private by the student.
- A roster field match is not proof of the physical identity of the person registering. The university must approve an identity-confirmation/activation process before operational use.
- Passwords are never stored in `RegistrationRequest`; Django's password hash is stored on the inactive user account only after a roster match.
- The source application records only normalized roster fields required by the project; it does not retain a publicly retrievable copy of the uploaded file.

## API endpoints

| Method | Endpoint | Permission |
|---|---|---|
| POST | `/api/v1/auth/login/` | Public, CSRF and throttled |
| POST | `/api/v1/auth/logout/` | Authenticated |
| GET | `/api/v1/auth/me/` | Authenticated |
| POST | `/api/v1/registration/` | Public, CSRF and throttled |
| GET | `/api/v1/registration/status/{reference}/` | Public bearer-reference lookup |
| GET/PATCH | `/api/v1/students/me/` | Authenticated; own linked student profile only |
| GET/POST | `/api/v1/admin/staff/` | System administrator |
| PATCH/POST | `/api/v1/admin/staff/{user_id}/` | System administrator |
| GET/POST | `/api/v1/admin/roster-imports/` | System administrator |
| GET | `/api/v1/admin/roster-imports/{batch_id}/` | System administrator |
| POST | `/api/v1/admin/roster-imports/{batch_id}/commit/` | System administrator |
| GET | `/api/v1/admin/registration-requests/` | System administrator |
| GET | `/api/v1/admin/official-students/?search=...` | System administrator; paginated roster search |
| PATCH | `/api/v1/admin/official-students/{record_id}/` | System administrator; mandatory correction reason and audit event |
| POST | `/api/v1/admin/registration-requests/{request_id}/decision/` | System administrator |

## Migration order

The custom user model is configured as `AUTH_USER_MODEL = "accounts.User"`. Generate the initial `accounts` migration and the `students`/`audit` migrations before migrating the local database:

```cmd
cd backend
python manage.py check
python manage.py makemigrations accounts students audit
python manage.py migrate
```

If `accounts/0001_initial.py` was already generated on the local machine, do not delete or regenerate it casually. Inspect `showmigrations` and the current migration state first.
