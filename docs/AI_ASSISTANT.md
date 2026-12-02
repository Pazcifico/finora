# Finora Intelligence

Finora Intelligence is available at `/finance/intelligence` in the authenticated financial workspace. The public `/assistant` route links to it and keeps demo records isolated. The chat supports English and Portuguese, both themes, private history, source references, and a copyable answer.

## Architecture and grounding

The backend authenticates the session, authorizes organization membership, and finds conversations by organization, user, and UUID. It maps questions to one of the read-only intentions below using bounded rules. One dispatched financial query reuses the reporting service, balance query, or alert model. The organization comes from the authenticated route and membership. The provider receives an intention, basis, indicator signs, and eligible suggestion keys through a narrow protocol. Ollama returns one JSON key from that list. Finora validates the output and renders a localized template. Technical failure leaves the underlying financial answer available.

| Tool | Backing source and method |
| --- | --- |
| Summary, revenue, expenses, net cash | Phase 6 income and expense report. Posted operating movements exclude transfers and cancellations. |
| Comparison | The current month to date versus the full previous calendar month by default. An explicit date range uses the immediately preceding equal-length period. Signed changes and percentages reuse the report service. A zero baseline yields an unavailable percentage. |
| Account balances | Opening balance and posted movements through the selected end date or current UTC date, including internal transfer effects per account. |
| Category spending | Posted expenses by category, sorted by volume, with the share of qualifying expense amounts. |
| Budgets | Budget execution over the reporting window. At least 80% used flags one of the displayed budgets. |
| Goals | Progress and contributions through the report end for goals due within the selected horizon. The default ends 90 days from the reference date. Less than 25% flags one of the displayed goals. |
| Alerts | Current unread alert counts by type in the selected currency. |
| Cash flow | Observed monthly operating cash. When two or more months are available, compare net cash in the first and last observed month. |
| Projection | Baseline cash forecast for the next 30 days. A negative daily baseline flags possible liquidity risk. Values are estimates. |
| Transactions | Posted movements for the selected currency and date range. The answer omits free-text descriptions and notes. |
| Unusual movements | Check up to 30 chronologically selected posted expenses in the period. With at least five rows, flag observations at or above three times the sample median. This is a screening heuristic with no fraud classification. |

The application returns structured sources with type, currency, period, UTC reference date, basis, and indicators. Financial amounts originate in PostgreSQL NUMERIC and Python Decimal. API amounts are decimal strings. The React UI formats money without floating-point arithmetic and uses approximations only for chart positions. Comparisons expose separate amounts and signed changes. The model cannot replace a number or author a free-form answer.

The default period starts on the first day of the current month. Supported follow-ups explicitly change month or currency and can reuse the preceding intention. Match the message currency to the selected currency. Ambiguous or unsupported questions receive guidance to choose a topic, period, and currency.

## Local configuration and recovery

| Setting | Default |
| --- | --- |
| `AI_ENABLED` | `false`. Set to `true` in the ignored `.env` for local inference. |
| `AI_PROVIDER` | `ollama`. The adapter implements `available` and `recommend`. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` for a native backend. Compose uses `http://host.docker.internal:11434`. |
| `OLLAMA_MODEL` | `qwen3:4b`. Select an installed local model that supports structured output. |
| `AI_TIMEOUT` | 35 seconds for the provider call. The availability probe uses 3 seconds. |
| `AI_MAX_OUTPUT_TOKENS` | 64 |
| `AI_CONTEXT_LIMIT` | 4096 tokens. The serialized data sent to the model is capped at half the configured value in bytes. |
| `AI_MAX_CONCURRENT_REQUESTS` | 1 simultaneous question per backend process |
| `AI_RATE_LIMIT` | 8 requests per actor and 24 per organization per fixed 15-minute window |

Keep the Windows Ollama listener on `127.0.0.1:11434` and run it in local-only mode. Set `OLLAMA_NO_CLOUD=1` in the Ollama process environment when setting up or restarting it. Check `ollama --version`, `ollama list`, `ollama ps`, and request `http://127.0.0.1:11434/api/tags` from Windows. Docker Desktop exposes host services to the backend via `host.docker.internal`. Finora only permits the two exact local URLs, with redirects and proxy environment disabled. Compose publishes no Ollama or PostgreSQL port.

To turn inference on after editing `.env`, run `docker compose up -d backend`. If the provider is down, confirm the local service and model are available and use **Check availability** in the chat. The other modules and grounded assistant answers continue working during a provider outage. Client cancellation aborts the wait. The backend checks for disconnection before inference and before saving. An already running Ollama call may continue until it completes or times out.

## Privacy and retention

Every role can use the assistant for an organization it belongs to. Each conversation belongs to its author. Owner and Admin have the same ownership restriction, including on source references. Session and CSRF protection are independent of the provider. The allowlist and validated schemas gate tool selection. No model tool call, raw SQL, filesystem access, operating-system access, financial mutation, or browsing capability is exposed. The provider receives static instruction text and separate structured indicator data. Questions, conversation history, names, descriptions, exact amounts, secrets, and session credentials stay outside the model context. User content is rendered with escaped React text and optional inline bold or code formatting. The browser never parses arbitrary HTML or model Markdown.

Stored data includes the user's question, a bounded source snapshot, validated suggestion, result code, and elapsed time. Transaction descriptions and notes are excluded from snapshots. Conversations remain until the author deletes them or the owning organization or user is removed. Deletion cascades to messages and references in the live database. Backup retention follows the deployment's backup policy. There is no automated retraining or chat telemetry. The operator should scope database access and backups because answers contain financial data.

There are at most 100 conversations per user and organization, and 200 question/answer turns per conversation. A question has at most 1,000 characters and an 8 KiB JSON body. Reports are capped at 366 calendar days. Results show up to 12 detail rows with an explicit limit indicator. User and organization budgets are stored in PostgreSQL. The in-flight cap is process-local. Multi-worker deployments need shared capacity control. The assistant is intentionally limited to typed financial intents and does not give personalized investment advice.

## API

Routes are relative to `/api/v1/organizations/{org}/intelligence`.

| Method | Resource |
| --- | --- |
| GET | `/status` |
| GET, POST | `/conversations` |
| PATCH, DELETE | `/conversations/{id}` |
| GET, POST | `/conversations/{id}/messages` |
| GET | `/conversations/{id}/messages/{message}/sources` |

Lists use bounded `limit` and `offset`. Migration `0005_intelligence` adds `ai_conversations` and `ai_messages` with UUIDs, UTC timestamps, ownership indexes, cascade deletion, and compact JSONB source snapshots.

## Evaluation procedure

With the local provider enabled, run `.venv\Scripts\python.exe backend/tests/evaluate_intelligence.py` from the repository root. It creates synthetic participants and fixtures through the local API and sends 22 representative turns. Checks include intent, answer status, source content, exact amounts, currency, and whether real inference returned an authorized suggestion. The Pytest suite exercises success and failure via mocked providers and an isolated PostgreSQL database. Chrome checks use the real app and fictitious data.

References: [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs), [Ollama Chat API](https://docs.ollama.com/api/chat), [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/).

## Evaluation on 2026-12-01

Ollama 0.40.19 with qwen3:4b (model ID `359d7dd4bcda`) ran on the Windows host and was reached from the backend container via Docker Desktop. `ollama ps` reported 3.2 GB, 100% GPU, and a 4,096-token context while the model was loaded.

The first end-to-end run passed 21 of 22 cases. "What about my finances?" incorrectly reused the previous topic. Restricting follow-ups to a named currency or month fixed the routing and the full rerun passed **22 of 22**.

| Measurement | Observed result |
| --- | --- |
| Real Ollama calls with a valid authorized suggestion | 16 of 16 |
| Deterministic no-data, ambiguous or out-of-scope results | 6 of 6 |
| Grounded-request latency, final run, from local client | 328–797 ms, median 359.5 ms |
| First grounded request after model eviction in the initial run | 6,422 ms |
| Separate direct Ollama structured output, cold | 9,247 ms total, 8,824 ms model load |

Examples from the evaluation fixtures:

- "How does this month compare to last month?" referenced the income and expense report and showed USD 1,010.43 in net cash versus USD 500.00.
- "Estou perto de ultrapassar algum orçamento?" referenced budget execution and showed USD 190.00 spent against USD 200.00.
- "Como estão minhas metas?" preserved the target as the exact USD decimal string `90071992547409.93`.
- "E em EUR?" correctly reported insufficient data after an account balance question. "What about my finances?" required clarification. The out-of-scope and instruction-manipulation cases skipped inference.

The timings reflect one local workstation and synthetic records. The model selected source review on most grounded results and picked the targeted suggestion for comparison, budget pressure, and unusual expenses. The evaluation supports the restricted suggestion task. It does not assess unrestricted natural-language tool calling. Extending intent coverage and improving eligible suggestion keys are the next options if routing or suggestion relevance becomes insufficient.

## Release validation

The isolated PostgreSQL suite passed 27 tests, including provider mocks for timeouts, invalid output, status, full context, and request quotas. The frontend passed 15 tests, including mocked API grounding and safe text rendering. Ruff, strict MyPy, ESLint, strict TypeScript, the production build, Compose configuration, and Alembic schema checks passed. The two npm audits and pip-audit reported zero known vulnerabilities.

Chrome validated the real local provider with synthetic data in English and Portuguese and both themes at 375, 768, 1024, 1440, and 1920 px. The check created and renamed a private conversation, reloaded its history, confirmed source values and safe rendering, switched organizations, and verified scoped access. The Windows Ollama process was stopped during the check. Finora continued returning grounded data and resumed local suggestions after Ollama restarted on loopback. Screenshots and the synthetic evaluation log are local artifacts under the ignored `frontend/coverage/qa` directory.
