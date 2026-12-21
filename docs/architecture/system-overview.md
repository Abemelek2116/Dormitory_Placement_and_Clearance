# System overview

```mermaid
flowchart TB
    Users[Administrator / Coordinator / Proctor / Student]
    React[React + TypeScript + Vite]
    API[Django REST Framework]
    Services[Domain services and authorization]
    DB[(PostgreSQL)]
    Users --> React
    React <-->|Same-origin JSON API| API
    API --> Services
    Services <--> DB
```

The frontend is a presentation client. Django owns authentication, authorization, validation, workflow decisions and database transactions. PostgreSQL owns persistent relational data and key uniqueness constraints.

This is a local-first academic demonstration. Public production deployment and real student data require university authorization and additional operational review.
