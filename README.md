<img src="frontend/public/finora.svg" alt="Finora logo" width="48" />

# Finora

**[Live Demo](https://finora.costacaio381.workers.dev)**

Finora is an independent portfolio project for cash management and financial planning. It brings day-to-day transactions, budgets, forecasts, and reports into one workspace for small-business owners, finance operators, and teams that manage separate organizations. It illustrates how a team can trace a change in cash from the dashboard to the underlying ledger.

The application runs locally as a full stack. A separate static portfolio edition runs on Cloudflare Workers Static Assets and can also be previewed locally. Both showcase modes use fictitious data. Finora has no documented real customers.

![Finora cash dashboard in the light theme](docs/portfolio/screenshots/dashboard-light.jpg)

[Case study](docs/portfolio/CASE_STUDY.md) · [Screenshot gallery](docs/portfolio/SCREENSHOTS.md) · [Publication checklist](docs/portfolio/PUBLICATION_CHECKLIST.md)

## Financial workflows

- Manage accounts, categories, transactions, transfers, and recurring entries within an organization.
- Track budgets, savings goals and alerts. Forecast cash, compare scenarios and view scheduled activity on a calendar.
- Run period-based reports, export PDF, XLSX or CSV, and preview CSV imports before a separate confirmation.
- Switch between organizations, manage roles as an owner, and review or revoke sessions.
- Work in English or Brazilian Portuguese with a responsive light or dark interface. Currency totals remain separate.

![Finora scenario comparison with a fictitious ledger](docs/portfolio/screenshots/scenarios.jpg)

## Architecture and stack

React, strict TypeScript, Vite, TanStack Query, React Router, i18next and Recharts power the UI. FastAPI and Pydantic validate requests. SQLAlchemy and Alembic manage PostgreSQL 16 persistence. Docker Compose packages the local stack and GitHub Actions runs CI.

```mermaid
flowchart LR
    Browser["Browser · Full-stack UI"] --> Web["Nginx · React assets and API proxy"]
    Web --> API["FastAPI · sessions, finances, reports"]
    API --> DB[("PostgreSQL · private Compose network")]
    API -. Optional local inference .-> Model["Ollama"]
    Bundle["Standalone portfolio build"] --> Demo["Browser · synthetic fixtures"]
```

[Architecture](docs/ARCHITECTURE.md) · [Financial engine](docs/FINANCIAL_ENGINE.md) · [Reporting](docs/REPORTING.md)

## Security and local AI

The API verifies authenticated sessions, role permissions and organization membership. The local deployment restricts HTTP to loopback and keeps PostgreSQL on its internal network. Financial calculations use Python `Decimal`, database `NUMERIC` and integer-based client formatting or arithmetic where applicable. The audit records the scope and residual risks. [Security audit](docs/SECURITY_AUDIT.md) · [Identity](docs/IDENTITY.md)

Finora Intelligence builds its financial facts and source references from authorized data. Optional local Ollama inference adds contextual suggestions. When inference is unavailable the full-stack assistant can still present its calculated facts. The static edition uses illustrative responses and makes no inference calls. [Assistant design and evaluation](docs/AI_ASSISTANT.md)

## Run locally

Use Docker Desktop with Compose for the full stack. The template defaults are intended for local development. Preserve an existing `.env`.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d postgres
docker compose run --build --rm backend alembic upgrade head
docker compose up -d --build --wait
```

Open [the local application](http://localhost:5173) and create a test account and organization. The API is available at [the local health endpoint](http://localhost:8000/api/v1/health). See the operations guide for configuration, optional Ollama and recovery. [Local operations](docs/DEPLOYMENT.md) · [Backup and restore](docs/BACKUP_RESTORE.md)

### Standalone portfolio demo

[Open the public portfolio demo](https://finora.costacaio381.workers.dev)

Use Node.js 22.23.5 and npm. From the repository root, run the following.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build:portfolio
npm.cmd exec vite preview -- --mode portfolio --host 127.0.0.1 --port 4189 --strictPort
```

Open [the local portfolio preview](http://127.0.0.1:4189). It uses browser-local fictitious data and simulated operations, independently of FastAPI, PostgreSQL and Ollama. The upload artifact is `frontend/dist-portfolio`. [Demo scope](docs/PORTFOLIO_DEMO.md) · [Cloudflare instructions](docs/portfolio/PUBLICATION_CHECKLIST.md#cloudflare-workers-static-assets)

## Tests and observed performance

The portfolio audit recorded 30 Pytest tests, 29 Vitest tests, 27 browser journeys and eight screens sampled with axe-core. Recorded line coverage is 90.88% in the backend and 71.46% in the frontend. The local assistant evaluation passed 22 cases, including 16 with real inference. [QA evidence](docs/QUALITY_ASSURANCE.md) · [Assistant evaluation](docs/AI_ASSISTANT.md)

With 5,000 fictitious ledger rows, the local ASGI benchmark measured p95 of 70.30 ms for the dashboard, 38.60 ms for reports and 24.08 ms for a 50-row CSV preview. These observations apply to the documented test environment. [Performance methodology](docs/PERFORMANCE.md)

```powershell
docker compose -p finora-identity-test -f compose.test.yml run --build --rm integration
# Run the following from frontend
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

## Release status and limitations

- Stage 8 closed with limitations for a portfolio demonstration using fictitious data. Frontend line coverage remains below the original 80% target.
- Manual Windows Narrator or NVDA review remains pending. The automated accessibility checks carry no WCAG conformance certification.
- Commercial security and infrastructure requirements remain open. The reviewed controls and dependency checks provide evidence limited to their scope. Absolute security cannot be guaranteed.
- This portfolio includes a standalone static demonstration and source for the local full stack. See the [copyright statement](COPYRIGHT.md) and [third-party notices](docs/portfolio/THIRD_PARTY_NOTICES.txt).

[Production readiness](docs/PRODUCTION_READINESS.md) · [Roadmap](ROADMAP.md)
