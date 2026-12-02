# Architecture

## Overview

Finora is a monorepository with separate frontend and backend applications. Docker Compose provides local orchestration for the web UI, API, and PostgreSQL.

```mermaid
flowchart LR
  Browser --> Frontend
  Frontend -->|REST JSON| Backend
  Backend --> PostgreSQL

  subgraph Docker Compose
    Frontend[React + Nginx]
    Backend[FastAPI]
    PostgreSQL[(PostgreSQL 16)]
  end
```

## Frontend

The frontend uses Vite, React, and strict TypeScript. Tailwind and CSS custom properties provide styling primitives and theme tokens. TanStack Query owns API connectivity state, React Router owns navigation, i18next owns translations, and Recharts renders dashboard charts.

The public dashboard and transaction pages share a browser-local demo ledger. The protected financial workspace uses organization-scoped API queries and invalidates them after committed writes. The backend health request runs independently of both ledgers.

## Backend

FastAPI exposes versioned REST endpoints under `/api/v1`. Pydantic validates configuration and request data. SQLAlchemy provides ORM and query abstractions; Alembic manages migrations. PostgreSQL is the sole persistent database.

The health endpoint is intentionally small and does not depend on database I/O.

The planning API reuses organization membership and the ledger transaction lock. Its budgets aggregate actual expenses, while goals, known future movements and hypothetical scenarios use independent storage. See the [planning guide](FINANCIAL_PLANNING.md).

## Database

PostgreSQL 16 uses a Docker named volume for local persistence. The database configuration is environment-driven. PostgreSQL is exposed only inside the Compose network; it does not publish a host port in the validated foundation. Money must be represented as `Decimal` in application logic and `NUMERIC` in database schemas.

## Security boundaries

The backend enforces session authentication and organization membership on identity APIs. The account area is protected and the demo workspace uses browser-local fictitious data. Credentialed CORS and CSRF checks use exact configured frontend origins. See the [identity guide](IDENTITY.md) for entity relationships, tenant authorization and deployment configuration.

## Deployment direction

CI validates backend and frontend independently. Containers remain stateless except PostgreSQL data in a named volume. Production deployment will require managed secrets, restrictive CORS, TLS, migration execution, and least-privilege database credentials.

## Future integration

AI providers will remain behind application interfaces. Ollama and external providers may be added through a provider abstraction without coupling financial domain services to provider SDKs.

## Reporting and data exchange

The finance API mounts organization-scoped report and import routers. Report services aggregate ledger data with SQLAlchemy and reuse planning projections. Rendering consumes validated report data as PDF, XLSX, or CSV. Migration `0004_reporting` adds `saved_reports`, `report_exports`, and `ledger_imports` for reusable filters, export metadata, and durable import receipts. React routes use the authenticated finance workspace and TanStack Query. See [Reporting](REPORTING.md).

## Finora Intelligence

The organization-scoped intelligence API orchestrates one validated read-only intent, a structured financial source snapshot, and optional local inference behind a provider protocol. Conversation and message records are private by organization and actor. AI settings are separate from identity and finance settings. See [AI Assistant](AI_ASSISTANT.md).


## Local release boundary

Compose binds frontend and backend ports to IPv4 loopback, leaves PostgreSQL internal, and probes backend database readiness. Uvicorn uses socket peers without forwarded-header trust in development. Nginx limits resources with a development Content Security Policy. See [production readiness](PRODUCTION_READINESS.md) for public deployment prerequisites.


## Portfolio and Full Stack release boundaries

The portfolio entry builds a separate static artifact using the demo shell and common components. It has a separate ledger storage key and no private routes or runtime API configuration. The regular entry retains the authenticated backend and optional Ollama. See [deployment](DEPLOYMENT.md).
