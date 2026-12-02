# Stage 8 quality assurance

## Results on 2026-12-01

| Validation | Baseline | After changes |
| --- | ---: | ---: |
| Pytest with disposable PostgreSQL | 27 passed | 29 passed |
| Vitest | 15 passed | 15 passed |
| Ruff, strict MyPy, ESLint, strict TypeScript, production build | Prior release baseline | Passed |
| Compose and Alembic schema check | Prior release baseline | Passed |
| Backend coverage | Unmeasured here | 90.62% lines (2,453/2,707), 67.20% branches (422/628) |
| Frontend V8 coverage | Unmeasured here | 36.54% lines (387/1,059), 25.85% branches (402/1,555) |

The additional PostgreSQL tests cover three users and three organizations, Owner/Admin/Member, unauthenticated visitors, unrelated users, and an error-safe readiness response during a simulated database outage. A separate disposable container confirmed a real connection refusal yields HTTP 503 and leaves liveness at 200. Existing tests cover identity, idempotency, transfer integrity, report serialization, CSV atomicity and model boundaries. These tests and the browser suite measure different aspects of coverage.

## Reproducible local browser journey

Run from `frontend`, against the loopback Compose stack. Install the tools locally using `npm install --no-save --package-lock=false --ignore-scripts playwright-core@1.65.2 axe-core@4.14.1`. Use `CHROME_PATH` if Chrome is installed at a different location. Run `node qa/release.mjs`. Each run creates new synthetic fixtures. The script exercises registration, login, report rendering with all export downloads, assistant chat and history, organization switching, and mobile settings through Chrome. Organization and ledger setup, planning, import and session enumeration use HTTP through the same browser context. Tenant switching, password change and logout run through the UI. Outputs are under `frontend/coverage/stage8`.

Chrome validated the assistant at 375, 768, 1024, 1440 and 1920 px, including English/light and Portuguese/dark. Parsed the PDF, XLSX and CSV from the browser workflow and checked the synthetic net amount of USD 106.00. The first browser run overlapped real model evaluation and timed out at the assistant. The isolated rerun passed. Run the model evaluation and browser suite sequentially while the inference concurrency limit is one.

## Accessibility

Axe-core reported zero automated violations on the desktop dashboard, desktop report preview and Portuguese dark mobile assistant. It returned one rule requiring manual review on each scan. Responsive width checks and semantic controls provide additional evidence. Manual screen-reader, keyboard-only, zoom, reduced motion, touch targets and a broader sampling of page states remain open. These results establish partial evidence against [WCAG 2.2](https://www.w3.org/TR/WCAG22/).

## Remaining acceptance work

Frontend unit coverage remains below the initial 80% target, particularly Finance, Planning, Reports and ReportImport. Browser coverage should expand from shared-session API setup to all write flows through UI controls. Complete a manual accessibility pass and isolated runtime fault exercises for PostgreSQL, interrupted writes and reconnects. Stage 8 evidence replaces the browser captures generated for this release pass. The first V8 run cleaned the default coverage output directory, including older untracked QA artifacts. Use `--coverage.reportsDirectory=coverage/vitest` to keep browser artifacts separate on future runs.

## Stage 8.1 release follow-up

| Metric | Stage 8 | Stage 8.1 |
| --- | ---: | ---: |
| PostgreSQL integration tests | 29 | 30 |
| Vitest tests | 15 | 25 |
| Backend lines / branches | 90.62% / 67.20% | 90.88% / 67.68% |
| Frontend lines / branches | 36.54% / 25.85% | 69.58% / 52.59% |

Backend regression also covers case-insensitive saved report name conflicts, idempotent save replay, and refusal and history recording of stale export revisions. The new frontend tests exercise account persistence, organization cache separation during loading, member restrictions, expired sessions, network recovery, report display, invalid CSV selection, budget utilization, exact amount validation and signed dashboard formatting. The planning test confirms an invalid fractional precision sends no request and the corrected write carries an idempotency key.

| Frontend module | Lines | Branches | Material unit coverage gap |
| --- | ---: | ---: | --- |
| Identity | 77.46% | 60.90% | Less-used membership and session error states |
| Finance | 71.51% | 53.28% | Alternate filters, pagination and editor combinations |
| FinanceDashboard | 52.00% | 40.62% | Chart/tooltips and populated auxiliary lists |
| Planning | 55.76% | 35.21% | Detail dialogs, status changes, calendar filtering and alternate scenarios |
| PlanningEditor | 65.71% | 58.97% | Optional adjustments, retry and edited forms |
| Reports | 60.74% | 44.67% | Saved configurations, download failure states and all pagination paths |
| ReportImport | 57.74% | 35.89% | Alternate mappings, preview paging and duplicate and error UI paths |
| Intelligence | 70.58% | 47.12% | Cancel, history paging and responses with plots |
| PlanningProjection / ReportChart | 0% | 0% | Browser covers rendering entry points. Chart-specific unit interaction remains open. |

Line coverage remains below the 80% target. The percentage includes all application source modules as in the baseline. The browser journey adds evidence for high-risk paths such as real finance writes, CSV confirmation, roles, chart entry points and organization switching. It is measured separately from the unit suite. Full per-file coverage is available in `frontend/coverage/vitest/index.html`.

### Reproduce the isolated release check

From the root, use `docker compose -p finora-release -f docker-compose.yml -f compose.release.yml` for subsequent commands. Start PostgreSQL with `up -d postgres`, apply migrations with `run --build --rm backend alembic upgrade head`, and start the stack with `up -d --build --wait`. The QA stack uses its own in-memory database and loopback ports. The normal development database and volumes are outside this procedure.

From `frontend`, install the pinned QA tools locally with `npm install --no-save --package-lock=false --ignore-scripts playwright-core@1.65.2 axe-core@4.14.1 @vitest/coverage-v8@5.1.2`. Run `node qa/release.mjs`, then run `frontend/qa/resilience.ps1` from the repository root. Browser evidence lands under `frontend/qa-artifacts/release`. Coverage writes under `frontend/coverage/vitest`. Earlier retained artifacts were copied to `frontend/qa-artifacts`.

### Browser and resilience evidence

The main journey passed browser registration and login, organization creation, accounts and categories, income and expense, editing and cancellation, transfers, recurrence setup and processing, budgets, goals and contributions, alerts, cash planning, scenarios, calendar, reports, three downloads, CSV import, chat, organization switching, session revocation, password change and logout. API requests prepare supporting fixtures or verify results. The read-only Member journey confirms list access and no creation or import availability. Browser exports were parsed as PDF, XLSX and CSV and matched USD 106.00 exactly.

Keyboard checks verified entering the account modal, Tab staying inside, Escape dismissal and focusing the trigger again. The browser checked visible keyboard focus, empty required input, reduced-motion preference, the availability touch target and 200% CSS zoom reflow. Axe-core checked login, transactions, alerts, calendar, dashboard, reports, import and the Portuguese dark mobile assistant. Each scan reported zero violations and one rule requiring manual assessment. Captures verify 375, 768, 1024, 1440 and 1920 px. Assistive-technology testing for announcements and a broader manual review of graph alternatives and focus order across routes remain open. These observations do not establish WCAG 2.2 AA conformance.

The browser simulated a dropped accounts request and recovered via Retry. It then deliberately dropped the response after a real CSV commit. Confirmation replay returned the same receipt and the UI said the batch was already imported. A revoked session returned 401. The isolated assistant was configured against an unreachable loopback Ollama endpoint and still displayed grounded data. The real inference code and model configuration are unchanged from Stage 8, whose evaluation passed 22/22 cases. The isolated backend was stopped and restarted, and PostgreSQL was paused and resumed. Readiness recovered and all 16 synthetic financial entries remained. The main stack stayed operational.

At the end of Stage 8.1, a complete manual accessibility pass, including an assistive-technology check, remained outstanding. Coverage gaps above the browser journey and further concurrency and interrupted-write scenarios remain explicit residual risks.


## Stage 8.2 closure

| Check | Stage 8.1 | Stage 8.2 |
| --- | ---: | ---: |
| Pytest with isolated PostgreSQL | 30 | 30 |
| Vitest | 25 | 29 |
| Backend coverage (lines / branches) | 90.88% / 67.68% | Unchanged backend baseline |
| Frontend coverage (lines / branches) | 69.58% / 52.59% | 71.46% / 55.61% |

Four frontend regression tests cover invalid monetary precision and idempotent retry after a failed account write, stale PDF export revisions, CSV rows rejected before confirmation, and the assistant showing actual financial sources when the model is unavailable. Existing tests cover expired sessions, role restrictions and cross-organization cache isolation. Ruff, strict MyPy, ESLint, strict TypeScript, production build, Alembic check and both Compose configurations passed. npm and pip audits reported no known vulnerabilities. The reviewed application binary is unchanged in Stage 8.2. Browser runs were repeated to collect evidence for the eight inconclusive axe results.

| Module | Lines | Branches | Coverage focus and residual gap |
| --- | ---: | ---: | --- |
| Finance | 72.78% | 55.21% | Monetary validation and same-key retry covered. Alternate editor, filter and paging combinations remain. |
| Identity | 77.46% | 60.90% | Identity/session E2E and backend coverage retained. Membership and session error variants remain. |
| Reports | 68.22% | 53.80% | Stale export covered. Saved configurations and paging variants remain. |
| ReportImport | 70.42% | 58.97% | Invalid rows and hidden confirmation covered. Other mappings and upload errors remain. |
| Intelligence | 71.56% | 50.57% | Unavailable provider and grounded display covered. Cancel and history pagination variants remain. |
| Planning | 55.76% | 35.21% | Main write and scenario paths covered by browser. Alternate filters and states remain. |
| PlanningEditor | 65.71% | 58.97% | Monetary precision covered. Adjustment edit variants remain. |
| FinanceDashboard | 52.00% | 40.62% | Signed values and large balance formatting covered. Populated chart tooltip interactions remain. |
| PlanningProjection / ReportChart | 0% | 0% | Browser checks real rendering. Unit chart interaction remains open. |

The 80% frontend goal remains unmet. The project owner accepted 71.46% frontend line coverage for synthetic, loopback-only portfolio demonstrations because the remaining branches are concentrated in additional UI variants and chart interactions, and the main workflows already have separate end-to-end and server evidence. The report includes all source modules. The acceptance reflects the automated tests, 27 E2E journeys and documented residual risks. It is limited to the local demonstration with fictitious data. Security certification, full WCAG conformance and commercial deployment remain outside this approval.

### Automated contrast follow-up

The only inconclusive axe-core rule in all eight screens was `color-contrast`. Its 38 targets were 37 selects and one SVG axis label. A second Chrome check computed foreground/background contrast for the closed selectors and the axis label. It omitted the decorative select arrow, whose right-hand placement is outside the text padding. All measured text ratios exceeded 4.5:1.

| Screen | Axe targets | Text contrast |
| --- | --- | ---: |
| Login | Language | 15.68:1 |
| Transactions | Language and six filters | 15.68:1 |
| Alerts | Language, currency, status | 15.68:1 |
| Calendar | Language, currency, source | 15.68:1 |
| Dashboard | Language, currency, period | 15.68:1 |
| Reports | Language, eight selectors, SVG axis label | 15.68:1 selects, 5.98:1 axis label |
| CSV import | Language, separator, eight column mappings | 15.68:1 |
| Intelligence, Portuguese dark | Language | 14.21:1 |

The native opened option list, option highlight and assistive-technology announcements still require Windows verification. The chart check covers the measured label, and equivalent information and narration still require the manual review below. Results and selectors are recorded in `frontend/qa-artifacts/release/closure-final.log`. The measurements do not establish broad WCAG conformance.

### Roteiro de revisão assistiva no Windows

Use o Chrome ou Edge com a pilha `finora-release` em `http://localhost:5181`, só com dados fictícios. Se precisar de uma conta preparada, abra PowerShell em `frontend` e execute o comando abaixo. Ele cria uma conta descartável e imprime somente o e-mail. Entre com a senha temporária escolhida e selecione **Release synthetic ledger**. Use inglês para os nomes abaixo e português/tema escuro no item do assistente.

```powershell
$qaPassword = Read-Host 'Senha temporária QA (12 a 128 caracteres)' -AsSecureString
$env:FINORA_QA_REVIEW_PASSWORD = [System.Net.NetworkCredential]::new('', $qaPassword).Password
try { node qa/release.mjs --prepare-review } finally {
    Remove-Item Env:FINORA_QA_REVIEW_PASSWORD -ErrorAction SilentlyContinue
}
```

- Narrador: `Win+Ctrl+Enter` liga/desliga. Se necessário, `Caps Lock+Espaço` alterna o modo de varredura. NVDA: abra o aplicativo e use `NVDA+Espaço` se precisar voltar ao modo de navegação.
- Em cada página, use `Ctrl+Home` e `H` para encontrar títulos, `Tab`/`Shift+Tab` para seguir o foco, `Enter` para acionar e as setas para revisar texto. Use `T` para a tabela de prévia quando existir. Abra um seletor com `Alt+Seta para baixo`, percorra opções com as setas e feche com `Esc`.
- Em cada seletor citado, verifique se o leitor anuncia **nome, valor atual e opções** e se texto e foco continuam distinguíveis com a lista nativa aberta. Em avisos, espere o anúncio após a ação, sem mover o foco para a mensagem.

| Página | Ação de teclado e resultado esperado |
| --- | --- |
| `/login` | Percorra idioma, e-mail, senha e **Sign in**. Faça uma tentativa com a senha errada da conta fictícia. O leitor anuncia o erro genérico e permite corrigir os campos. |
| `/finance/transactions` | Percorra idioma, moeda, direção, conta, categoria, ordenação e inclusão de canceladas. Explore **Add record**, confirme o nome do diálogo, pressione `Esc` e confira o retorno ao botão. |
| `/finance/alerts` | Percorra idioma, moeda e status. Leia o tipo e o estado do alerta fictício. O estado deve ser compreensível sem depender de cor. |
| `/finance/calendar` | Percorra idioma, moeda, mês e origem. Abra uma movimentação do calendário e ouça título, data e origem. `Esc` deve voltar ao evento. |
| `/finance` | Percorra idioma, moeda e período. Use `H` e as setas para localizar saldo, resultado e categorias. Confira se os valores principais do gráfico têm texto equivalente. |
| `/finance/reports` | Percorra idioma, tipo, moeda, período, filtros, comparação e configurações salvas. Execute um relatório com dados. Use `T` se houver tabela e leia cabeçalhos e valores. Compare o rótulo do eixo com a informação textual. |
| `/finance/import` | Percorra idioma, separador e mapeamento com um CSV de teste. A prévia deve ler cabeçalhos e estado por linha. Use o modelo local se precisar de um arquivo. Não é necessário confirmar. |
| `/finance/intelligence` | Em português e tema escuro, confira **Idioma**, disponibilidade, conversa e campo de mensagem. Envie uma pergunta na pilha isolada. O estado de processamento e as fontes da resposta devem ser anunciados ou alcançáveis por teclado, inclusive com o modelo indisponível. |

Registre `rota | Narrador/NVDA e versão | navegador | ação | esperado | observado | passou/falhou`. Descreva o primeiro resultado divergente sem incluir senhas. Envie a lista para registrar os resultados. A aceitação da cobertura para a demonstração local já foi registrada. As verificações manuais continuam pendentes.

[Comandos do Narrador](https://support.microsoft.com/en-us/accessibility/windows/narrator/chapter-3-using-scan-mode) · [Guia do NVDA](https://download.nvaccess.org/releases/stable/documentation/en/userGuide.html)

### Manual review status

Stage 8 is closed with limitations exclusively for a local portfolio demonstration with fictitious data. The project owner explicitly accepted frontend coverage of 71.46% lines and 55.61% branches, the outstanding Narrator or NVDA review, the absence of full WCAG certification, and the documented commercial security and infrastructure requirements. The manual review was not performed and is required before commercial deployment.
