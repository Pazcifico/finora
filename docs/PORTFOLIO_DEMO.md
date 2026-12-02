# Finora Public Demo

The portfolio bundle uses a dedicated React entry and shares the Finora shell, theme, translations, dashboard, ledger and fictitious seed with the full application. It runs entirely in the browser and uses a dedicated local-storage key for simulated ledger edits. Projected results, category totals, budget alerts and assistant examples all derive from that same ledger. Currency selection uses separate sample ledgers, with no implicit currency conversion.

| Surface | Available behavior |
| --- | --- |
| Overview and transactions | Browse, filter, add, edit or remove fictitious ledger records using preset descriptions and amounts. |
| Accounts, categories and transfers | Inspect derived balances, category totals and a sample internal reserve transfer. |
| Budgets, goals and alerts | Inspect budget consumption, the illustrative reserve goal and threshold alerts. |
| Planning, scenarios and calendar | Inspect a baseline forecast, change the assumed income with presets, and browse dated sample movements. |
| Reports and Intelligence | Inspect cash results and choose sample questions with prewritten explanations evaluated on the fictitious ledger. |
| Settings | Change language, theme and currency or restore the original ledger. |

Authenticated operations, file exchange and account administration are available in the local Full Stack build. The portfolio does not request personal details or real financial data. It does not use inference. Browser edits are device-specific and restoring the original ledger replaces those edits. The project has not made a WCAG conformance claim.

## Local preview

```powershell
cd frontend
npm ci
npm run build:portfolio
npm exec vite preview -- --mode portfolio --host 127.0.0.1 --port 4189 --strictPort
```

Open `http://127.0.0.1:4189`. To reproduce the browser checks, install the pinned Playwright Core version documented in [QA](QUALITY_ASSURANCE.md), then run `node qa/portfolio.mjs` instead of starting preview separately. Browser evidence is under `frontend/qa-artifacts/stage9`. Vite preview exercises the document CSP and the SPA routing. The [public deployment](DEPLOYMENT.md#cloudflare-workers-static-assets) documents the live Workers headers, status codes and fallback behavior.

The build output is `dist-portfolio`. It contains only static assets. A build-time check rejects private endpoint, credential and internal-host signatures. React Router's inert URL-parser fallback is allowlisted, and the browser test checks that requests stay on the demo origin. CSP disallows all programmatic connections. Hashed assets are configured for immutable caching. HTML revalidates. Known routes use browser history, unknown application routes show the localized not-found screen, and a direct request for a missing asset on the deployed Workers origin can fall back to the SPA HTML. See [deployment](DEPLOYMENT.md).
