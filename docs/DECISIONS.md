# Technical Decisions

## Monorepository

A monorepository keeps frontend, backend, infrastructure, tests, and documentation aligned in the same review and release flow.

## React and Vite

React provides a mature component ecosystem. Vite provides fast development and predictable production builds.

## Strict TypeScript

Strict mode is enabled to catch unresolved types and unsafe frontend data handling early.

## FastAPI

FastAPI provides typed request handling, OpenAPI documentation, and an asynchronous Python ecosystem suitable for REST APIs.

## Python 3.11

Python 3.11 is used for stable modern type syntax and broad dependency compatibility.

## PostgreSQL

PostgreSQL provides transactions, constraints, and native `NUMERIC` support required for financial data.

## SQLAlchemy and Alembic

SQLAlchemy centralizes database access and Alembic provides reproducible schema migrations.

## Docker Compose

Compose provides an accessible cross-platform local stack with PostgreSQL, backend, and frontend services.

## TanStack Query

Server state is isolated from local UI state and handled through caching, loading, error, and retry semantics.

## Decimal and NUMERIC

Financial values require exact decimal representation. Floating-point types must not be used for money.

## REST before an AI abstraction

The first stage exposes and validates a conventional HTTP boundary. AI integration remains deferred until domain services and security boundaries exist.

## PostgreSQL network exposure

PostgreSQL is intentionally not published to the host in the foundation. Backend containers reach it through the Compose service name `postgres`, reducing the local attack surface while retaining Docker-hosted development use.

## Dependency hardening strategy

Known dependency findings are addressed through compatible upgrades and lockfile reproducibility. Forced npm audit fixes are rejected because they may cross major API boundaries. Major frontend migrations are performed only with migration review and executable validation.

Local development, GitHub Actions, and the Docker frontend build use Node.js 22.23.5 (LTS) to keep the frontend toolchain reproducible.

Tailwind CSS remains on v3 for this stage because v4 changes CSS directives, configuration, and browser targeting. Upgrading Tailwind will be scheduled as a focused UI migration rather than bundled with security remediation.

## Backend test transport

FastAPI tests use `httpx2` ASGI transport rather than Starlette TestClient. This removes the Starlette/HTTPX deprecation warning and keeps the application boundary tested without starting an external server process.

## Browser-local demo ledger

Stage 2 stores fictitious entries and preferences in localStorage. Transaction amounts use integer minor units, tagged with their source currency. The currency selector switches between separate ledgers. It applies no exchange rates. Dashboard metrics, chart buckets, and budget utilization derive from the selected ledger. The balance compares current cumulative net with the cumulative net before the selected period.

React Router defines the workspace routes. The dashboard loads its chart code on demand. The API health indicator uses TanStack Query and remains independent of the demo ledger.

## Web identity and tenant boundary

Opaque, PostgreSQL-backed sessions support immediate revocation and keep credentials out of React state and browser storage. Cookies carry the random secret and the database stores its digest. Argon2id protects passwords. Organization access derives from explicit membership on each request, and the selected organization is a session preference. See the [identity guide](IDENTITY.md).

## Cash ledger and financial concurrency

Current balances derive from opening balances and committed movements. A transfer is a single record with two account effects. The API uses decimal strings and the frontend uses bigint minor units. Financial writers serialize by organization, using composite foreign keys, request idempotency keys and unique recurrence occurrences. The [financial engine guide](FINANCIAL_ENGINE.md) explains the model and tradeoffs.

## Planning and simulations

Budgets reference real ledger spending. Savings intent, scheduled future movements and scenario adjustments use separate tables. Forecasts combine observed cash with scheduled flows and a deterministic 30-day historical estimate. Relative chart coordinates keep the full decimal strings available for exact display. See the [planning guide](FINANCIAL_PLANNING.md).

## Stage 6 reporting dependencies and processing

ReportLab renders A4 PDFs directly in Python 3.11 with a bundled font and vector graphics. openpyxl generates styled XLSX files and allows explicit text cell types to preserve precision and prevent formula interpretation. pypdf is a test dependency used to verify rendered PDF content and pagination. CSV uses the Python standard library. Synchronous exports use bounded ranges, rows, request rates, and renderer concurrency. Export history retains metadata only. CSV confirmation is atomic and uses a persistent receipt for idempotency.

## Stage 7 local inference and read-only intent routing

Use Ollama and the installed qwen3:4b model through the existing HTTP client. Keep source selection, tool arguments, and monetary facts deterministic on the server. The model chooses one validated action label from a bounded small-model JSON response. A failed inference preserves the grounded answer. Histories snapshot cited indicators alongside each turn and remain private to the author.


## Stage 8 readiness and audit measurements

Keep process liveness independent of database availability. Compose readiness queries PostgreSQL and reports dependency failure through a generic 503. Run authenticated performance sampling against disposable synthetic data and measure unit coverage separately from browser journeys.


## Stage 9 static portfolio and non-destructive restoration

Use an independent Vite portfolio mode and prepare a static host. Cloudflare Pages was considered during preparation. The published release uses Cloudflare Workers Static Assets. Keep the alternative entry free of private routes and use CSP and build verification as independent safeguards. Restore PostgreSQL archives only to fresh database names and require explicit confirmation. Store compact request diagnostics using server-generated correlation IDs.
