# Stage 8 security audit

## Plan

Review session and membership boundaries first, followed by monetary integrity, file processing, model boundaries and runtime configuration. Use code review and regression tests for authorization and input validation. Keep integration fixtures in the dedicated PostgreSQL test environment. Use synthetic data for browser checks and bounded local benchmarks. Collect aggregate timings and findings without recording credentials or financial payloads. Preserve existing volumes and data.

## Audit scope

- Identity and access: registration, sessions, organizations, roles and owner audit.
- Finance: accounts, categories, transactions, transfers, recurrences, budgets, goals, alerts, projections and scenarios.
- Data exchange: report filters, saved reports, history, export rendering and CSV preview/confirmation.
- Intelligence: conversation author isolation, structured responses, Ollama configuration, deadlines and limits.
- Runtime: PostgreSQL, backend, Nginx, Docker networking, CI, dependency and Git history review.


## Inventory

The deployed OpenAPI exposes 85 operations across two system endpoints, identity, organization management, finance, planning, reports, imports and intelligence. The complete local method/path list is generated from `/openapi.json`. SQLAlchemy declares 26 tables across identity (6), ledger (7), planning (8), reporting/exchange (3) and intelligence (2). Alembic revisions run from `0001_identity` to `0005_intelligence`. Development runs PostgreSQL 16, Python/FastAPI, Nginx/React, and optional Windows Ollama. CI runs isolated database tests and the frontend build.

| Surface | Principal permissions and relevant writes |
| --- | --- |
| Identity and organization | Public credentials entry, authenticated session management and organization creation/selection, role-controlled membership mutations |
| Ledger and planning | Tenant membership for reads, Owner/Admin for ledger or planning mutations, Owner for financial audit |
| Reporting and exchange | Member can run reports and view saved filters. Owner/Admin can save, export and import. Admin export history is actor-scoped. |
| Intelligence | Author can create, rename, delete and ask within a conversation in an authorized organization. The model only selects an allowlisted suggestion. |
| Frontend | Public demo, login and registration, authenticated account settings and `/finance/:section?` including reporting, import and intelligence. |
| Configuration | `FINORA_ENVIRONMENT`, `FINORA_SESSION_SECONDS`, `FINORA_SECRET_KEY`, `FINORA_DATABASE_URL`, `FINORA_CORS_ORIGINS`, `POSTGRES_*`, `VITE_API_BASE_URL`, `AI_*`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, and the local Compose Ollama address override. |

Dependency inventory comes from `backend/requirements.txt` and `frontend/package-lock.json`. Both npm advisories and pip-audit reported zero known findings. These checks cover package advisories. The Git history check used tracked filenames and selected private-key/token signatures and returned no matches. It was a targeted scan and does not exclude other secret formats. Bandit, Semgrep, Gitleaks, Trivy, k6 and Locust were absent from PATH. No global tools were installed.

## Findings

| ID | Severity | Observation and impact | Change and evidence | State |
| --- | --- | --- | --- | --- |
| QA-01 | Medium | Local development HTTP was published on all interfaces, which enlarged reachability when host networking allowed it. | Bind API and frontend ports to IPv4 loopback. Checked Compose mappings and reran Chrome. The local backend disables forwarded-header handling. | Fixed |
| QA-02 | Medium | The original Nginx policy lacked a default and script restriction, reducing browser defense in depth. A separate code-execution flaw would be needed for direct impact. | Deny resources by default and constrain scripts, connections, images and fonts. Retain inline styles required by charts. Verified report downloads and assistant rendering through Chrome. | Fixed |
| QA-03 | Medium | The backend health check returned healthy even on a database outage. This could route requests to an unready instance. | Separate liveness from DB readiness and return a generic 503 on database connectivity and pool timeout errors. Regression uses a simulated DB failure. Compose now probes readiness. | Fixed |
| QA-04 | Medium | Public signup would lack MFA, email verification and recovery. The impact depends on deployment enrollment and identity policy. | Documented as production gate. | Open for production |
| QA-05 | Medium | Export/inference concurrency limits are process-local. DB-backed rate counters are shared and use fixed windows. A multi-worker setup changes total simultaneous load. | Documented distributed capacity and trusted-proxy prerequisites. | Open for multi-worker rollout |
| QA-06 | Informational | Coverage and validation are uneven. The test matrix checks family list boundaries, and individual resource cases rely on focused integration tests. | Added a broad role matrix and a reproducible Chrome path. Full access cross-product, assistive technology, runtime fault exercises and OS image scanning remain open. | Partial |

No critical or high vulnerability was confirmed in the checks completed. Authentication regression evidence includes password change, session revocation and expiry, generic responses, secure settings and CSRF. The role test covers three tenant owners, with roles assigned in the first tenant and access denied to both unauthenticated callers and authenticated nonmembers. Application-level authorization and relational constraints support tenant scoping. The checks do not certify every object/action combination.

## Finance and intelligence evidence

The isolated suite exercises exact amounts, legitimate large values, transfer conservation, duplicate handling, scenario reads, atomic import, and spreadsheet escaping. The real browser downloaded all three formats and parsers verified matching test totals. The Ollama evaluation returned 22/22, with 16 genuine model calls. Existing mock tests cover empty, invalid and unauthorized suggestion values, timeout, concurrency and rate limiting. The provider received typed summary context. Recorded observations support the constrained tool and response design. Broader adversarial model evaluation and runtime outage drills remain open for this stage.

Stage 8 is closed with limitations for a local portfolio demonstration with fictitious data. See [QA results](QUALITY_ASSURANCE.md) and [production readiness](PRODUCTION_READINESS.md). For the expected port-publishing behavior, see [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/).


## Stage 8.1 follow-up

The Git review was extended with patterns for additional cloud keys, GitHub and Slack tokens, JWTs and live payment keys. It printed filenames only and found no matches. Gitleaks was unavailable. Custom signatures cannot detect every credential format. The original permission matrix remains green. The browser suite exercises a read-only Member account and denies CSV import, and backend tests cover both a database connection failure and a pool timeout with the same generic 503. The isolated recovery script verified backend restart and PostgreSQL pause/resume with the same financial row count.

Two usability defects were confirmed and fixed. QA-07 (Low) records focus returning to the document after Escape instead of the connected trigger. The shared dialog now restores focus explicitly. QA-08 (Low) records a long provider-status message causing mobile horizontal overflow. The button now wraps, and the real browser checks the five widths with the provider disconnected.


## Stage 8.2 disposition

Advisory checks and the isolated authorization and integrity suites passed again. The frontend now regression-tests a failed write retried with its original key, stale export rejection, invalid CSV rows, and an unavailable assistant provider. No application behavior, infrastructure or deployment scope was added in this round. Earlier release findings and the limitations of the targeted Git scan still apply. The project owner accepted the documented residual risks for a local portfolio demonstration with fictitious data. Manual Narrator or NVDA verification remains pending before commercial deployment. No security certification or commercial approval was granted. See [closure evidence and checklist](QUALITY_ASSURANCE.md#stage-82-closure).
