# Technology stack and compatibility baseline

Version baseline checked 9 December 2026. The implementation uses pinned package versions; the final npm lockfile must be generated on a network-enabled setup machine and committed.

| Component | Version | Notes |
|---|---:|---|
| Python | 3.13+ | Local inspected runtime: 3.13.5 |
| Django | 5.2.20 | LTS branch selected for extended support |
| Django REST Framework | 3.18.3 | Published package classifiers include Django 5.2 |
| Psycopg | 3.3.10 | PostgreSQL driver |
| PostgreSQL | 18.7 target | PostgreSQL service required |
| Node.js | 26 LTS recommended | Vite 8 accepts Node 22.12+; inspected runtime is 22.16.0 |
| React / React DOM | 19.3.1 | UI runtime |
| React Router | 8.5.4 | Client-side routing |
| Vite | 8.4.2 | Development/build tooling |
| TypeScript | 7.0.2 | Static typing |
| `@types/react` | 19.3.3 | React types |
| `@types/react-dom` | 19.3.0 | React DOM types |
| `@types/node` | 26.6.11 | Vite/Node config types |
| Tailwind CSS | 4.3.5 | Design system utilities |
| TanStack Query | 5.108.7 | Server-state management |
| React Hook Form | 7.93.0 | Form state |
| Zod | 4.6.7 | Schema validation |
| Lucide React | 1.89.0 | Icons |
| Vitest | 5.1.2 | Frontend tests |
| Playwright | 1.65.2 | Browser E2E tests |

Sources checked during architecture selection: official Django download/support pages, Django 5.2.20 release notes, DRF 3.18.3 release notes and package metadata, Node.js release status, PostgreSQL versioning, Vite guide, React versions and npm package release metadata.
