# Deployment and local operations

Finora has two release artifacts. The static portfolio demo is suitable for a future public presentation with fictitious data. Full Stack is a local Docker Compose application with authentication, PostgreSQL and optional Ollama. The commercial release gates are in [Production readiness](PRODUCTION_READINESS.md).

## Static hosting choice

| Option | Fit for this repository |
| --- | --- |
| Cloudflare Pages | Chosen for Stage 10 consideration. Serves a prebuilt static artifact, supports headers through `_headers`, and routes direct SPA requests to the root index when there is no root 404 file. |
| Vercel | Technically viable with explicit SPA rewrites and equivalent header configuration. |
| GitHub Pages | Suitable for static assets and a custom 404 page. Browser-history routing on a project subpath would need a different base/routing strategy or prebuilt route entries. |

See [Pages routing](https://developers.cloudflare.com/pages/configuration/serving-pages/), [Pages headers](https://developers.cloudflare.com/pages/configuration/headers/), [Vercel rewrites](https://vercel.com/docs/routing/rewrites), and [GitHub Pages 404 behavior](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-custom-404-page-for-your-github-pages-site).

Run `npm ci` and `npm run build:portfolio` from `frontend` with the repository's pinned Node 22 version. Deployable files are in `frontend/dist-portfolio`. Use a root-origin host. Build mode `portfolio` selects the static entry and has no API environment variable to configure. The normal `npm run build` writes to `frontend/dist` and accepts the existing Full Stack API base setting.

The deployment was prepared locally. For Stage 10, after authorization, review the current provider terms and upload only the static artifact. Verify root and direct routes, the missing-asset 404, cache headers, CSP, reset behavior and zero private network calls on the final origin. Keep the prior validated artifact available for rollback. Hosting plans, transfer quotas, custom domains and DNS costs depend on the release date. No paid service, custom domain, hosted database or model inference is needed for the artifact itself.

## Full Stack on Docker Desktop

From the repository root, copy `.env.example` to `.env` only on first use. Keep it local. Choose a dedicated development secret and credentials before first initialization. An existing PostgreSQL volume retains roles created at initialization. Coordinate credential changes with the database role rather than editing the environment in isolation.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up -d postgres
docker compose build
docker compose run --rm backend alembic upgrade head
docker compose up -d --wait
docker compose exec -T backend alembic check
docker compose ps
```

Open `http://localhost:5173`. The API binds to loopback port 8000, and PostgreSQL uses the internal Compose network and the existing named volume. The containers retain their non-root application users, capability restrictions and health checks. Use `docker compose stop` and `docker compose up -d --wait` for interruption and recovery. For upgrades, take a validated archive first, then rebuild, migrate and check readiness. See [Backup and restore](BACKUP_RESTORE.md).

### Optional Ollama

Start the installed Ollama service on the host loopback listener, confirm `ollama list` includes the local `qwen3:4b` model, and follow [Intelligence configuration](AI_ASSISTANT.md). Set `AI_ENABLED=true` in the ignored local environment and recreate the backend. Docker Desktop uses `host.docker.internal:11434`. Keep the host listener in loopback and use local-only inference. The static demo has no model service.

### Diagnostics

- `GET /api/v1/health` checks API liveness. `GET /api/v1/ready` checks PostgreSQL connectivity and reports a generic 503 if unavailable.
- Response header `X-Request-ID` matches the server-generated ID in the request log. Uvicorn prefixes the structured JSON payload. Fields include ID, route template, status and duration. The request log omits bodies, headers, query strings and raw paths.
- Use `docker compose ps`, `docker compose logs --tail 80 backend` and `docker compose logs --tail 80 postgres`. Use `docker compose exec -T backend alembic current` to inspect migration state. Diagnose port conflicts or connection settings locally and avoid sharing unredacted operational logs.
- Consider Prometheus for aggregates, Grafana for dashboards and a protected central log collector only when commercial operating needs justify them.

GitHub Actions is configured for lockfile installation, both builds, tests, type checks, linters, package advisories and PostgreSQL integration tests with migration checks. CI has no publication step. Image OS scanning and a dedicated secret scanner remain release gates where the required tooling is available.

## Stage 9 local validation

The release checks passed with 30 Pytest tests on isolated PostgreSQL, 29 Vitest tests, Ruff, strict MyPy, ESLint, strict TypeScript, both production builds, Compose configuration and Alembic schema validation. Both npm audit modes and pip-audit reported zero known vulnerabilities. The local containers were rebuilt without deleting their volumes. The readiness response and structured request log used the same request ID.

The Chrome portfolio run verified direct routes, the localized not-found route, seeded transaction changes and reset, cash scenarios, example Intelligence answers, both themes and languages, mobile navigation and five widths (375, 768, 1024, 1440 and 1920 px). It recorded zero private network requests and zero console errors. The PostgreSQL drill used fictitious data and matched the original ledger count, exact sum, fingerprint, and Alembic revision after restoration. Existing targets and checksum mismatches were rejected.

Dedicated image and secret scanners were unavailable locally. The reviewed scope includes package advisories, the repository signature check and the portfolio artifact check. Cloudflare-specific behavior still needs confirmation on the final origin during an authorized publication.
