# Finora publication checklist

## Local release evidence

Stage 10 was reviewed against the Stage 9 foundation and its portfolio-only audit. The current frontend rerun used the installed Node 26.13.1. Docker and CI retain the pinned Node 22.23.5 baseline. The rerun passed 30 Pytest tests with isolated PostgreSQL, 29 Vitest tests, ESLint, TypeScript strict builds, Ruff, MyPy strict and both production bundles. Full and production npm audits and the Python requirements audit reported zero known vulnerabilities at the time of execution. The browser run against the static bundle passed route and deep-link navigation, simulated edits and reset, scenarios, illustrative assistant responses, themes, locales and five viewport widths. It observed no API or off-origin requests. The full-stack capture journey used a disposable fictitious organization on the isolated release stack.

The audit scope remains limited to portfolio use with synthetic data. Manual Narrator or NVDA review, WCAG conformance assessment and production security and infrastructure gates remain open. The frontend achieved 71.46% line coverage against an initial 80% goal. These checks cannot guarantee absolute security. [QA](../QUALITY_ASSURANCE.md) · [Production readiness](../PRODUCTION_READINESS.md)

## GitHub

- Review the proposed public history and current tree with `git log --all`, `git ls-files`, `git status --short --ignored` and `git show --stat HEAD`. The initial review included ten prior commits, checked filenames for operational artifacts and searched committed text for common private-key and token patterns and Windows user/workspace paths. Only the example environment templates matched the historical environment/artifact filename review. The targeted secret and path patterns found no matches. These checks have limited detection scope.
- The public source is prepared as a separate snapshot without the development commit history. Use the account-provided GitHub noreply for the snapshot commit.
- Check that the planned tree contains only source, lockfiles, documentation, example configuration and approved images. Keep private `.env` files, histories or exports with real records, database archives, logs, raw QA evidence, installed dependencies and generated bundles outside the Git upload. Scan new screenshots independently for browser chrome, contact details, identifiers or real financial records.
- Review the repo-specific license and third-party obligations separately. The production npm dependency inventory has 57 entries with MIT, ISC, Apache-2.0, BSD-3-Clause and a combined SPDX expression represented. Backend requirements declare MIT, BSD variants, Apache-2.0 and Unlicense among others. Psycopg declares LGPLv3 in the installed metadata. Before redistributing any backend image or binary, check wheel and base-image notices, bundled libraries and their specific redistribution obligations. For static deployment, inspect the final bundle and preserve all applicable dependency license texts and copyright notices. A package metadata inventory cannot establish full redistribution compliance. Confirm rights to the Finora logo and all included visual material before publication.
- The public snapshot reserves the rights in original material. See the [copyright statement](../../COPYRIGHT.md) and [static bundle notices](THIRD_PARTY_NOTICES.txt).
- Publish updates only from the separate [public repository](https://github.com/Pazcifico/finora) using the account-provided GitHub noreply. Review author and committer metadata, the staged changes and the target branch before pushing. Keep the development history private.

## Cloudflare Workers Static Assets

1. Build the portfolio from the locked dependencies on Node 22. Deploy only `frontend/dist-portfolio`. Keep the generated third-party notices and the supplemental es-toolkit NOTICE with the deployment. Regenerate notices after any dependency or bundle change.
2. Upload the static artifact with its contents at `/`. Use `auto-trailing-slash` for HTML handling and `single-page-application` for not found handling. The live origin is [Finora](https://finora.costacaio381.workers.dev).
3. Check HTTPS, direct routes, MIME types for real assets, cache headers and the security policy. Requests under `/assets/` can receive fallback HTML for missing files and match the immutable rule. Confirm that requested JavaScript and CSS are present and served with the correct MIME types.
4. Use a clean browser profile to check fictitious data, the simulated assistant, and the absence of off-origin and API requests. See [recorded hosting checks](../DEPLOYMENT.md#cloudflare-workers-static-assets).

[Workers Static Assets](https://developers.cloudflare.com/workers/static-assets/) ? [SPA routing](https://developers.cloudflare.com/workers/static-assets/routing/single-page-application/) ? [Headers](https://developers.cloudflare.com/workers/static-assets/headers/)

## Owner decisions

Keep the full-stack environment private and preserve the portfolio-only scope. Review publication metadata and third-party notices before future updates.
