# Finora technical case study

## Project overview

Finora is an independent portfolio application developed with AI-assisted tools and checked through automated tests, hands-on browser work, and operational drills. Its two deliverables are a local full-stack financial workspace and a standalone static walkthrough with fictitious data.

## Business problem

Small teams can lose traceability when transactions, cash forecasts and reports live in separate spreadsheets. Teams managing more than one organization also need explicit boundaries around who may view or change a ledger.

## Proposed solution

Finora connects the ledger, planning assumptions and reporting views inside the selected organization. A separate static build allows reviewers to navigate the product without setting up financial infrastructure.

## Key features

Accounts, transfers and recurring entries feed the ledger. Budgets, goals, alerts, projections, scenarios and the calendar support planning. Reports include comparison and PDF, XLSX and CSV downloads. CSV import provides a separate preview and confirmation. A bilingual UI supports light and dark themes. [Planning](../FINANCIAL_PLANNING.md) · [Reporting](../REPORTING.md)

## Technical architecture

React and strict TypeScript handle interaction. TanStack Query manages API state and FastAPI validates requests through Pydantic. SQLAlchemy persists records in PostgreSQL 16 and Alembic versions the schema. Nginx serves the full-stack UI and proxies API requests. [Architecture](../ARCHITECTURE.md)

## Security decisions

Server-side sessions use cookies with HttpOnly and SameSite controls, plus Secure when configured for HTTPS. The API checks session validity, origins and mutation protections. Sessions can be revoked and password changes revoke other sessions. Role restrictions also apply to imports and exports. CSV and spreadsheet output defensively handle formula-like text, and document formats have explicit limits. [Identity](../IDENTITY.md) · [Reporting](../REPORTING.md) · [Security audit](../SECURITY_AUDIT.md)

## Multi-tenant architecture

Organization selection provides application context. The server separately verifies active membership and role for scoped operations. Browser and backend tests cover organization switching and restrictions on cross-tenant access. [Identity](../IDENTITY.md) · [QA](../QUALITY_ASSURANCE.md)

## Financial data integrity

Python `Decimal` and PostgreSQL `NUMERIC` preserve monetary precision. The client uses `BigInt` for exact minor-unit handling where applicable. Totals remain separate by currency. Transfers preserve both sides of an operation and idempotency protects against accidental replays. CSV confirmation applies atomically, with explicit handling for a repeated batch. [Financial engine](../FINANCIAL_ENGINE.md) · [Reporting](../REPORTING.md)

## AI integration

The application computes financial facts and traces their sources before invoking the optional local Ollama provider for suggestions. Provider failure still leaves the deterministic data available. Twenty-two evaluation cases passed, including sixteen using real inference. The static edition renders illustrative responses with no model calls. [AI assistant](../AI_ASSISTANT.md)

## Testing strategy

Pytest covers backend behavior and PostgreSQL integration. Vitest covers frontend behavior. The release audit recorded 30 backend tests, 29 frontend tests, 27 end-to-end journeys and eight axe-core screen samples. Reviewers can reproduce isolated financial fixtures, session checks and resilience cases without changing development data. [QA](../QUALITY_ASSURANCE.md)

## Performance results

At 5,000 fictitious ledger rows in the documented local ASGI benchmark, dashboard p95 was 70.30 ms, report p95 was 38.60 ms, and 50-row CSV preview p95 was 24.08 ms. Measured Ollama latency depends on local hardware and model warm-up. [Benchmark](../PERFORMANCE.md)

## Deployment strategy

Docker Compose binds the local web and API to loopback and keeps the database on the internal network. GitHub Actions defines automated validation. Stage 9 exercised backup and restoration in isolation, including rejection of invalid archives and populated targets. The static bundle is prepared for a separately authorized Cloudflare Pages upload. [Deployment](../DEPLOYMENT.md) · [Recovery](../BACKUP_RESTORE.md) · [Publication](PUBLICATION_CHECKLIST.md)

## Challenges and solutions

- **Financial precision across layers.** Money travels as decimal values through the API and application, with exact representations at persistence and client formatting boundaries.
- **A lost response during import.** A committed batch can be retried without inserting the same transactions again. Browser resilience checks exercise this case.
- **Model downtime.** Deterministic facts stay available even when the optional inference provider cannot respond.
- **Testing without disturbing local records.** Release and restore exercises use isolated PostgreSQL instances and fictitious fixtures. [QA](../QUALITY_ASSURANCE.md) · [Recovery](../BACKUP_RESTORE.md)

## Limitations

The audit applies to portfolio use with fictitious data. Frontend line coverage reached 71.46%, below the initial 80% target. Manual Narrator or NVDA review is pending and WCAG conformance is uncertified. Commercial infrastructure and security work remain open. Security cannot be guaranteed absolutely. Finora has no documented real customers. [Production readiness](../PRODUCTION_READINESS.md)

## Future improvements

Complete manual assistive-technology review, close the commercial authentication and infrastructure requirements, and extend regression coverage around critical workflows. Validate operational and recovery targets against an actual deployment architecture before offering commercial use. [Production readiness](../PRODUCTION_READINESS.md)
