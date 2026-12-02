# Roadmap

## Completed: Stages 0 and 1 — Environment and Foundation

- Monorepository structure
- React and TypeScript frontend foundation
- FastAPI and Python 3.11 backend foundation
- PostgreSQL and Docker Compose configuration
- Health endpoint
- Initial tests and CI
- Architecture and permanent development documentation

## Completed: Stage 1.1 — Foundation Validation

- Frontend dependencies installed and reproduced with `package-lock.json`.
- Frontend Vitest, ESLint, strict TypeScript, and production build validated.
- Docker Compose, PostgreSQL, backend, and frontend containers validated.
- Backend health, PostgreSQL readiness, and SQLAlchemy connectivity validated.
- Frontend-to-backend communication validated in a browser.
- Backend pytest, Ruff, and MyPy validated.
- PostgreSQL port removed from host exposure; access remains internal to Compose.

## Completed: Stage 1.2 — Hardening and Dependency Updates

- Frontend npm audit reduced from 9 findings to 0 known vulnerabilities.
- Production npm audit reduced from 3 moderate findings to 0 vulnerabilities.
- Python pip-audit reduced from 18 findings across python-dotenv, pytest, and Starlette to 0 known vulnerabilities.
- React 19, React Router 7, i18next 27, Vite 8, Vitest 5, and compatible TypeScript tooling installed.
- Starlette TestClient warning migrated to httpx2 ASGI testing.
- Backend and frontend container privilege restrictions documented and enabled.
- PostgreSQL remains isolated from the host network.
- Security audit process documented in `docs/SECURITY.md`.

## Completed: Stage 2 — Premium Frontend & Design System

- Responsive application shell, Finora branding, shared components, and light/dark design tokens.
- Overview metrics and charts and browser-local demo transaction management.
- Persisted EN-US/PT-BR, theme, and currency preferences.
- Settings and clearly identified planned areas for Budgets, Reports, and AI Assistant.

## Completed: Stage 2.1 — UI/UX Polish

- Refined sidebar scrolling, dashboard density, monetary formatting, and theme contrast.
- Added accessible budget thresholds and discrete cash-flow bars for observed date ranges.

## Completed: Stage 3 — Identity, Authentication & Security

- Add users, organizations, roles and owner-managed memberships.
- Use Argon2id and opaque, PostgreSQL-backed sessions with expiry and revocation.
- Scope organization and session operations to authorized users.
- Add identity migrations, audit events, security headers and focused integration tests.

## Completed: Stage 4 — Financial Engine & Real Data Persistence

- Store tenant-scoped accounts, categories, transactions, transfers and recurrence rules.
- Derive balances and cash summaries from persisted movements with exact cents and per-currency views.
- Provide bounded transaction filters, audit events and controlled recurrence processing.

## Completed: Stage 5 — Budget Management & Financial Planning

- Add period and category budgets, savings goals and organization alert rules.
- Forecast cash and compare scenarios with separately stored hypothetical movements.
- Show actual and scheduled events in the financial calendar.

## Completed: Stage 6 — Financial Reports, Analytics & Data Exchange

- Add nine authenticated reports, period comparisons, and organization-scoped configurations.
- Generate PDF, XLSX, and CSV exports with paged export history.
- Preview and confirm atomic, idempotent CSV imports.
- Document report methodology, precision, permissions, and operational limits.

## Completed: Stage 7 — Finora Intelligence

- Add an authenticated bilingual assistant backed by deterministic financial sources and optional local Ollama inference.
- Persist private conversations, financial source references, and bounded operational metadata.
- Validate precision, tenant isolation, provider fallback, and local model behavior with fictitious data.

## Future: Demonstration Mode

- Add clearly fictitious seeded data.
- Add an isolated demonstration tenant.
- Prevent mixing demo data with authenticated tenant data.

## Closed with limitations for portfolio demonstrations: Stage 8 — Final Quality Assurance, Security & Performance Audit

- Validate the local release boundary, tenant roles, core regression suite and synthetic browser journey.
- Record coverage, findings, performance and remaining production gates.
- Stage 8.1 added isolated interface journeys, storage separation, recovery drills, and accessibility regressions. Stage 8.2 passed automated closure checks. The project owner accepted the demonstration-only coverage and residual risks. Manual Windows assistive-technology verification remains pending before commercial deployment. This closure applies only to local demonstrations with fictitious data. See [Quality Assurance](docs/QUALITY_ASSURANCE.md#stage-82-closure).

## Completed: Stage 9 — Deployment & Portfolio Infrastructure

- Build an independent, fictitious static portfolio edition and prepare static hosting headers and routing.
- Preserve the loopback Full Stack edition and verify its backup, recovery and request diagnostics.
- Validate both artifacts locally. Public deployment requires separate owner authorization.

## Future: Internationalization and Theming

- Extend Portuguese and English coverage as domain features ship.
- Extend the established themes, locale controls, and currency formatting to domain workflows.

## Completed: Stage 10 — International Portfolio & Release Preparation

- Prepare the English README, technical case study, screenshot gallery, video scripts, and drafts for Upwork, Fiverr and Contra.
- Validate both builds and review the publication surface. Record Git author privacy, licensing and third-party notice decisions.
- The public snapshot is on GitHub and the static demo runs on Cloudflare Workers Static Assets. The Stage 8 limitations and commercial readiness gates still apply. See the [publication checklist](docs/portfolio/PUBLICATION_CHECKLIST.md).
