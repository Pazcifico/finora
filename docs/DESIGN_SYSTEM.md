# Finora design system

## Color

| Token | Light | Dark |
|---|---|---|
| Canvas | `#F4F7FA` | `#101824` |
| Surface | `#FFFFFF` | `#172332` |
| Text | `#142438` | `#EDF3FA` |
| Muted text | `#546579` | `#AFBED0` |
| Border | `#DFE7ED` | `#33445A` |
| Sidebar | `#101D2D` | `#101D2D` |
| Primary fill | `#08775D` | `#08775D` |
| Positive text | `#08775D` | `#71E2BA` |
| Negative text | `#AA303E` | `#FF9FA9` |
| Budget warning | `#84500C` | `#F4C37D` |
| Budget track | `#E6EDF2` | `#26384D` |

Color and theme tokens live in `frontend/src/styles.css`. Charts use four distinct theme colors, with labels and formatted values for interpretation. The offset bars of the Finora SVG mark suggest ledger entries and form the initial F. The same SVG serves as the favicon and sidebar mark.

## Type and spacing

The interface uses a local sans-serif stack headed by Manrope and Segoe UI. Headings and metrics use tighter tracking. Monetary figures use tabular numerals for easy scanning. The layout uses an 8 px spacing base, with compact controls around 8–12 px apart and broader groups around 16–24 px apart. Panels use 13 px corners, fine borders, and subtle shadows.

## Components and interaction

- **Shell and navigation.** Desktop sidebar with collapse control, localized breadcrumb, currency and language selectors, theme toggle, demo profile, and navigation dialog on mobile.
- **Panels and metrics.** Shared panel surface for charts, ledger, settings, and planned features. Metric cards combine the value and comparison basis.
- **Budget indicators.** Native meters use emerald below 80%, amber from 80% through 100%, and red above 100%. Near, reached, and exceeded states have text and an icon. The fill stops at the limit and the label retains actual utilization. Screen readers receive the spent amount, limit, percentage, and state.
- **Transactions.** Shared ledger table, filter controls, empty state, pagination, and validated create/edit form. Deletion requires confirmation.
- **Feedback.** Toasts announce CRUD outcomes. A skeleton represents pending content. The connectivity control exposes a retry when the backend is unavailable.
- **Dialogs and tooltips.** Native modal dialogs contain keyboard focus and support Escape. Icon actions have accessible names and tooltips on focus and hover.

## Accessibility and responsive layout

The shell includes a skip link, visible focus, semantic headings and tables, labeled inputs, live status messages, and reduced-motion styling. Metrics and category lists expose chart summaries as text. Positive and negative changes retain signed values alongside color.

The desktop sidebar becomes a dialog at 900 px and below. At 640 px and below, overview panels stack, metrics form two columns, and tables prioritize descriptions, dates, amounts, and available actions. The layout caps content width on large monitors.

The desktop sidebar scrolls only when its contents exceed the available height and uses a thin, muted scrollbar. The dashboard uses shorter metric panels and a cash-flow plot sized with the viewport height.

## Financial planning

The authenticated planning workspace uses the same metric panels, accessible dialogs and budget meters as the cash workspace. Scheduled calendar events use dashed borders and a source label. Scenario forecasts use a dashed series with an explicit hypothetical label.

## Demo data

The active currency selects a separate fictitious USD, BRL, or EUR ledger. EN-US and PT-BR preferences control currency, date, percentages, and translated labels. Theme, locale, currency, and demo transactions are scoped to the browser. Budget limits are illustrative and scaled to the selected period.

Cash flow groups integer minor units into six contiguous date ranges. Side-by-side bars show the observed income and expense totals for each range. Tooltips display both dates and full currency amounts. Compact monetary notation is reserved for chart axes.

## Financial reports and CSV import

The authenticated report center uses the shared financial workspace panels, controls, table overflow, status feedback, and theme tokens. Charts use exact localized tooltips and have tabular data alongside them. The import wizard uses labeled column selectors and explicit confirmation with row feedback. Both pages use the English and Portuguese dictionaries and adapt the field grids to narrow screens.

## Finora Intelligence

The chat uses shared themed panels, controls and tables. The conversation list sits beside the thread on wide screens and stacks above it on mobile. Answers show factual metrics, interpretations, suggestions, and source details with distinct labels. Processing and error states use accessible announcements. Question formatting supports escaped inline bold and code, and charts use the report chart components.
