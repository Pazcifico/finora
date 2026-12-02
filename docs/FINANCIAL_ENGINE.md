# Financial engine

## Data model

| Table | Purpose |
|---|---|
| financial_accounts | Organization-owned accounts in USD, BRL or EUR, with opening balance, type, name, description and archive flag. |
| transaction_categories | Organization-owned income or expense categories with editable name, icon and color. |
| financial_transactions | Cash income and expense, account, category, financial date, currency, notes, creation actor, timestamps, optional recurrence linkage and optional cancellation timestamp. |
| financial_transfers | Same-currency source and destination accounts, positive amount, financial date, description, creation actor and cancellation timestamp. |
| recurring_transaction_rules | Account, category, direction, amount, start date, next occurrence, optional end date, frequency and active state. |
| financial_audit_events | Organization, actor, action, resource identifier and UTC event time. |
| financial_idempotency | Organization, actor, write key, normalized request fingerprint, and resource identifier for duplicate prevention. |

Alembic revision `0002_finance` adds the financial tables to the identity schema. Foreign keys that include the organization UUID prevent cross-organization account, category and recurrence references. Account references also include currency, and category references include direction. UUIDs identify records, technical timestamps use UTC, and financial dates are date-only. New organizations receive starter categories in the organization creation transaction. Existing organizations can create their own categories.

## Money and balance

The API accepts decimal strings with at most twelve integer digits and two decimal places. Numeric JSON values, exponent notation, excess precision, and non-positive movement amounts are rejected. Valid values are normalized to two places without rounding away user-supplied precision. PostgreSQL stores `NUMERIC(18,2)`, and Python uses `Decimal`. The frontend parses response strings into bigint minor units. Chart coordinates and percentages are approximate display values. Financial labels and tooltips display exact amounts.

Opening balance is the recorded starting cash position. It may be positive, zero or negative and has no implicit dated income or expense entry. Opening balance and account currency are fixed at creation. Current balance adds uncancelled income and incoming transfers to the opening balance and subtracts expenses and outgoing transfers dated through the current UTC date. Negative balances are allowed. Archived accounts still contribute to balance and retain their records. Archived categories remain associated with historical movements. Archiving an account or category also pauses its active recurrence rules.

Cash result is income minus expense in the selected period. It is a cash-flow view. The dashboard uses SQL sums grouped by date and category, with six discrete buckets, a previous period of equal duration and a recent-entry limit. Balance and distribution include all recorded account activity through today, independent of the period filter. Each view uses exactly one currency. No conversion is performed. Opening balances apply to the ledger baseline and are not part of period activity.

## Transfers and cancellation

A transfer is one row representing both account movements. It has zero impact on consolidated balance within its currency and is excluded from operating income and expenses. Source and destination must be distinct, active, same-currency accounts belonging to the organization. Cancellation removes both impacts in the same commit and preserves the record. Transactions are also cancelled logically. Edits can move a transaction only between accounts in its original currency.

## Recurrences

An Owner or Admin can request manual processing of due rules through the current UTC date. The processor posts up to 100 occurrences per execution and uses the original day of the month as an anchor. For a shorter month it uses the last day and restores the original day when possible. Annual February 29 rules use February 28 in non-leap years. The optional end date is inclusive. Paused rules keep their scheduling cursor and may catch up when resumed. Each successful occurrence and its next-date update commit together. A unique rule/date constraint prevents duplicate posting, including after cancellation of a generated entry. There is no background scheduler.

## Idempotency and concurrency

Supply an `Idempotency-Key` UUID on resource creation. A repeated key with the same validated payload returns the existing resource. A different payload or action with that key returns 409. Keys are scoped to the organization and actor. Cancellations and archives are repeatable and record an event only when state changes.

Financial writers serialize on the organization row after the identity session has been checked. The lock covers validation, writes, audit rows and cursor updates. Dashboard and paginated transaction reads take a shared lock to keep their results internally consistent. Distinct organizations use separate locks. The current coarse lock prioritizes correctness over write throughput within one organization.

## Permissions and audit

| Operation | Owner | Admin | Member | Other organization or guest |
|---|---|---|---|---|
| View records and dashboard | Yes | Yes | Yes | Denied |
| Create, edit, archive or cancel records | Yes | Yes | No | Denied |
| Configure or process recurrences | Yes | Yes | No | Denied |
| Read financial audit events | Yes | No | No | Denied |

Middleware preserves Stage 3 sessions and CSRF controls, and the server checks membership on every finance request. The selected organization is a UI preference. Audit events record actions, actors, identifiers and timestamps. They omit amounts, notes and credentials. This is an application-level audit history rather than a tamper-evident log or a set of historical record snapshots. Production retention, protected backups, monitoring, and privileged database access remain deployment responsibilities.

## Routes

All financial endpoints are below `/api/v1/organizations/{org}/finance`; the interactive API is available at `/docs`.

- `GET/POST /accounts`, `PUT/DELETE /accounts/{id}`
- `GET/POST /categories`, `PUT/DELETE /categories/{id}`
- `GET/POST /transactions`, `GET/PUT/DELETE /transactions/{id}`
- `GET/POST /transfers`, `DELETE /transfers/{id}`
- `GET/POST /recurrences`, `PATCH /recurrences/{id}`, `POST /recurrences/process`
- `GET /dashboard` returns totals, prior-period totals, flow, category distribution, recent movements and account balances in one response.
- `GET /dashboard/flow` and `GET /dashboard/categories` return the corresponding aggregates independently.
- `GET /audit` returns the owner's paginated financial audit.

Resource lists use bounded pagination. Amount sorting without a currency filter groups nominal results by currency. The workspace fetches account and category directories in pages to populate selectors.

## Scope

The real workspace is available at `/finance`. The public dashboard remains a browser-local demo. This stage covers cash operations and storage. Accrual accounting, bank reconciliation, currency exchange, payment processing and advanced budgeting remain outside this scope.
