# Financial planning

## Data model

Revision `0003_planning` adds eight tenant-scoped tables.

| Table | Role |
|---|---|
| `budgets` | Expense category, currency, inclusive date range, period, limit, and archive flag. |
| `financial_goals` and `goal_contributions` | Savings objective, deadline, priority, status, and append-only contributions. |
| `financial_alert_rules` and `financial_alerts` | One configurable rule per currency and event type, and deduplicated internal alert history. |
| `planning_scenarios` and `scenario_adjustments` | Forecast percentage changes and dated hypothetical cash movements or investments. |
| `planning_movements` | Known future receipts and payments maintained separately from the ledger. |

A budget has one category, so a separate allocation table adds no necessary relationship. Composite foreign keys enforce the organization and expense direction on budget category links and the organization on contribution and scenario child links. Scenario edits replace the current set of hypothetical adjustments within one transaction. The financial audit records actor, resource, operation, and UTC time.

## Budgets

Calendar months, quarters and years must begin on their first day. Custom periods have explicit inclusive boundaries, capped at 3,660 days. Within one category and currency, active budget periods cannot overlap. The parent organization write lock serializes the overlap check and insert. Archive preserves the record, then removes it from active summaries and overlap checks.

Spending sums posted, uncancelled expenses with matching tenant, date, category, and currency. The summary includes budgets covering the requested date. Remaining and excess are separately summed per budget, so an underspend in one category never hides an overspend in another. Evolution groups recorded consumption by calendar month within the budget. The detail displays exact spent, remaining and excess values. Usage is green below 80%, amber from 80% through 100%, and red above 100%, with text and icons.

## Goals and contributions

Goals can be active, paused, completed or archived. Contributions require an active goal and a valid date through today. The last contribution that reaches or exceeds the objective completes the goal atomically. A higher revised objective reopens an incomplete goal. Currency is fixed so existing contributions retain their original unit. A contribution records savings intent and does not post a ledger movement or affect account balances.

## Alerts

Budget near, at and over limit and goal near deadline or complete rules have defaults. Owners and Admins can create per-currency overrides or disable them. The defaults are 80% for a near-budget warning and 14 days for a deadline. Reached and exceeded compare to the 100% limit. A balance alert requires an explicit threshold for the organization's consolidated cash in one currency.

Relevant ledger, budget, goal and alert-rule changes evaluate alerts in the same transaction. The Evaluate action checks time-dependent conditions on demand. There is no background scheduler or external delivery channel. The database deduplicates budget severity per budget period, goal deadline per goal and target date, goal completion per goal, and low balance per breach episode. A positive recovery observed during an evaluation allows a new low-balance episode. Alert read status is shared inside the organization and can be marked by Owner or Admin. Archived records can remain visible in alert history.

## Projection and scenarios

The 30, 60 and 90-day horizons begin tomorrow in UTC. Each point starts with today's nominal ledger balance for one currency. Known flows include saved future movements and active, forecastable recurrence dates. A materialized recurrence in the horizon is excluded from expansion by its rule and occurrence date. Cancelled occurrences are also suppressed. Overdue occurrences through today remain the responsibility of the recurrence processor. Forecasting never posts a ledger transaction.

The estimate projects the trailing 30 calendar days of net, uncancelled, non-recurring ledger income and expense evenly over the horizon. It excludes recurrence-generated entries from the estimated rate to reduce double counting. Cumulative estimates use half-even cent rounding. Recurrence and future movement assumptions remain scheduled values. Historical receipts and expenses are shown separately, and the forecast identifies known and estimated components.

Saved scenarios change estimated income and expense by an explicit number of basis points, and optionally add dated hypothetical receipts, expenses or investments. Changes apply only to the simulation. The API returns the base and alternate series together for comparison. The calendar shows posted entries, scheduled future items, and active goal deadlines by month, filtered by currency and event source. The calendar is paginated.

## Precision

API amounts are decimal strings. New planning resources accept up to 16 integer digits and two decimals, matching PostgreSQL `NUMERIC(18,2)`. Inputs with excess fractional precision are rejected. Ledger write limits remain unchanged. SQL stores and sums numeric values, and Python computes with `Decimal`. Real frontend currency, variance and progress calculations use `BigInt` minor units or basis points. Charts use bounded numeric coordinates derived from scaled integers. Exact monetary strings remain available in labels and tooltips.

## Permissions and isolation

| Operation | Owner | Admin | Member |
|---|---|---|---|
| Read own organization's budgets, goals, alerts, calendar and projections | Yes | Yes | Yes |
| Manage resources, contribute, evaluate alerts or mark them read | Yes | Yes | No |
| Read financial audit metadata | Yes | No | No |

The caller's session and membership are checked for every endpoint. Mutations reuse CSRF enforcement, organization write locks and idempotency keys for creates. Projections and summaries use shared locks so their dependent reads agree. The public demo remains separate. The planning features use one currency per view and represent cash-guidance estimates. They do not provide accrual accounting, taxation, bank reconciliation or currency conversion. Historical audit retention and tamper evidence remain deployment limits.

## API and navigation

All API paths are relative to `/api/v1/organizations/{org}/finance`.

- `/budgets`, `/budgets/{id}`, and `/budgets/summary`
- `/goals`, `/goals/{id}`, and `/goals/{id}/contributions`
- `/alert-rules`, `/alert-rules/{id}`, `/alerts`, `/alerts/{id}/read`, and `/alerts/evaluate`
- `/planned-movements`, `/planned-movements/{id}`, and `/projections`
- `/scenarios`, `/scenarios/{id}`, and `/calendar`

The authenticated workspace adds Budgets, Financial Goals, Cash Planning, Financial Calendar, Scenario Simulator and Financial Alerts. The dashboard shows current budgets and unread alerts for the selected currency.
