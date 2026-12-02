# Security Policy and Audit Record

## Scope

This document records the foundation hardening baseline. The Stage 3 threat model, session and tenant controls, residual risks and secure production configuration are in the [identity guide](IDENTITY.md).

Stage 4 applies the same server-side membership and CSRF checks to the real ledger. Composite PostgreSQL foreign keys prevent cross-tenant references. Financial audit metadata is owner-only. Review the [financial engine guide](FINANCIAL_ENGINE.md) for retention, immutability and organization-lock limitations.

Stage 5 preserves those controls for planning reads and writes. Budget overlap checks and alert generation share the organization write lock. Alert keys enforce deduplication in PostgreSQL. Scenario evaluation only reads the ledger. See the [planning guide](FINANCIAL_PLANNING.md).

## Dependency Audit Comparison

### Frontend baseline

Before hardening:

- 9 total vulnerabilities: 2 critical, 1 high, 6 moderate.
- Production: 3 moderate vulnerabilities in `i18next` and `react-router-dom`.
- Development: vulnerabilities in Vite, Vitest, Vite tooling, and transitive test tooling.

Before audit identifiers included:

- i18next: GHSA-6jcc-5g8w-32mx.
- React Router: GHSA-wrjc-x8rr-h8h6 and GHSA-337j-9hxr-rhxg.
- Vitest: GHSA-5xrq-8626-4rwp and GHSA-82fw-gwwq-j7x9.
- Tinypool: GHSA-5gmw-xhrv-c9v3 and GHSA-85c8-ppgw-ccpr.
- Vite and esbuild advisories affecting development-server and toolchain paths.

### Frontend after hardening

- `npm audit --omit=dev`: 0 vulnerabilities.
- `npm audit`: 0 vulnerabilities.
- React and React DOM: 19.3.1.
- React Router DOM: 7.18.7.
- i18next: 27.2.10.
- react-i18next: 18.0.3.
- Recharts: 3.11.3.
- TanStack Query: 5.108.4.
- Vite: 8.4.0.
- Vitest: 5.1.2.
- TypeScript: 5.9.3.
- ESLint: 10.16.0.
- typescript-eslint: 8.74.0.
- PostCSS: 8.5.34.
- Tailwind CSS remains 3.4.19 because v4 requires a broader CSS/config migration and is not part of this vulnerability remediation.

Local development, GitHub Actions, and the Docker frontend build use Node.js 22.23.5 (LTS).

### Python baseline and after hardening

Before hardening, `pip-audit` reported 18 known vulnerability entries across:

- `python-dotenv` 1.0.1.
- `pytest` 8.3.4.
- `starlette` 0.41.3.

After hardening, `pip-audit` reports no known vulnerabilities.

Updated core versions include:

- FastAPI 0.165.0.
- Pydantic 2.14.4.
- pydantic-settings 2.16.3.
- python-dotenv 1.2.4.
- SQLAlchemy 2.0.58.
- Uvicorn 0.55.0.
- pytest 9.2.0.
- Ruff 0.17.6.
- MyPy 2.4.1.
- httpx2 2.17.0 for ASGI testing.

The TestClient/HTTPX warning was resolved by replacing FastAPI TestClient tests with `httpx2.AsyncClient` and `ASGITransport`; tests remain enabled and execute without deprecation warnings.

## Infrastructure Hardening

- PostgreSQL is not published to the host; it is only exposed on the internal Compose network.
- Backend and frontend containers use `no-new-privileges:true` and drop Linux capabilities.
- The backend runs as a dedicated non-root `finora` user.
- The frontend uses `nginxinc/nginx-unprivileged` and listens on port 8080 inside its container.
- Frontend port 5173 is mapped to container port 8080.
- `.env` is gitignored; only `.env.example` is committed.
- `.dockerignore` prevents environment files and generated caches from entering build contexts.
- CORS remains restricted to explicit local frontend origins.
- Docker health checks verify backend and PostgreSQL readiness.
- Compose does not delete PostgreSQL volumes during normal rebuild or restart operations.

## Residual Risk

- Secrets in `.env` are development placeholders and must be replaced with a secret manager in deployment.
- Tailwind CSS 3 remains outside the major migration scope because upgrading to v4 changes CSS configuration and browser behavior broadly.
- A future production deployment requires TLS, reverse-proxy headers, database secret rotation, and external observability.
- Dependency audits reflect advisory databases available on the audit date and must be repeated before releases.

## Release Policy

Before a release:

1. Run `npm ci`, `npm audit`, and `npm audit --omit=dev`.
2. Run frontend tests, lint, strict type checking, and production build.
3. Run `pip-audit -r backend/requirements.txt`, Pytest, Ruff, and MyPy.
4. Rebuild Compose images and verify health/readiness endpoints.
5. Review advisories that require major upgrades instead of applying forced fixes.

## Reports and CSV exchange

Organization membership and role checks protect report queries and references. Owner and Admin can extract data or import transactions, with Admin history limited to the actor's exports. Mutation endpoints use session and CSRF checks. Filters travel in validated request bodies. Export renderers use local assets and constrained filenames. XLSX literal cells and CSV escaping protect spreadsheet readers. Bounded CSV input is parsed as data and revalidated at confirmation under a database lock. Review the [permissions and limits](REPORTING.md).

## Finora Intelligence

The model receives only intent, basis, signed indicator classifications and eligible suggestion keys. Financial values, user text and secrets stay outside its context. The local HTTP adapter uses exact destinations, fixed API paths, bounded responses and no redirects or environment proxies. Tenant and actor checks protect conversations even from other administrators. See [privacy, retention and operational limits](AI_ASSISTANT.md).


## Stage 8 current audit

The local stack uses loopback publication, a restrictive resource policy, and database readiness. The deployment trust model, findings, and unverified areas are documented in the [Stage 8 security audit](SECURITY_AUDIT.md).


## Stage 8.1 regression checks

The release checks exercise the loopback-only runtime boundary, strict CSP, authorization by role, database readiness and recovery. The Chromium journey tests an unavailable model on the isolated backend and loss of the response to an already committed import. See [audit results](SECURITY_AUDIT.md).


## Portfolio artifact and local archive boundary

The static artifact has a restrictive CSP with `connect-src 'none'`, build checks for private configuration, and a network-isolation browser check. Transaction inputs use preset fictional values. The Full Stack API stays in loopback and logs server-generated correlation IDs with route templates. PostgreSQL archives remain local, require a checksum and trusted provenance, and can only be restored into a new database through the supplied utility. See [Portfolio demo](PORTFOLIO_DEMO.md) and [Backup and restore](BACKUP_RESTORE.md).
