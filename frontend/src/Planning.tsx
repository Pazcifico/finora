import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useState, type ReactNode } from "react";
import { Link, Navigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { AlertCircle, CheckCircle2, TriangleAlert } from "lucide-react";
import { displayDate } from "./demo";
import { formatAmount, formatPercent, minorUnits, type Category, type Currency } from "./financeData";
import { ApiError, identityApi, type Organization } from "./identityApi";
import {
  alertKinds, budgetState, todayDate, unitOptions, type Alert, type AlertRule, type Budget, type BudgetSummary,
  type Calendar, type CalendarEvent, type Contribution, type Goal, type Movement, type Plan, type Projection, type Scenario,
  planningPages, type PlanningPage,
} from "./planningData";
import { PlanningEditor, type Field, type PlanEdit, type PlanWrite } from "./PlanningEditor";
import { Empty, Modal, Panel } from "./ui";

const ProjectionView = lazy(() => import("./PlanningProjection"));
const PAGE_SIZE = 20;

function usePlanning<T>(user: string, org: string, path: string | null) {
  return useQuery({
    queryKey: ["finance", user, org, "planning", path],
    enabled: path !== null, gcTime: 0, retry: false,
    queryFn: () => identityApi<T>(`/organizations/${org}/finance${path}`),
  });
}

function expired(error: unknown) {
  return error instanceof ApiError && error.status === 401;
}

function useCash(currency: Currency) {
  const { i18n } = useTranslation();
  return (value: string) => formatAmount(value, currency, i18n.language);
}

function Progress({ amount, limit, currency, state }: {
  amount: string; limit: string; currency: Currency; state?: Budget["state"];
}) {
  const { t, i18n } = useTranslation();
  const cash = useCash(currency);
  const basisPoints = minorUnits(amount) * 10000n / minorUnits(limit);
  const className = state === "over" ? "budgetOver" : state === "reached" ? "budgetReached" : state === "near" ? "budgetNear" : "";
  const Icon = state === "over" ? AlertCircle : state === "near" || state === "reached" ? TriangleAlert : CheckCircle2;
  const status = state ? t(budgetState[state]) : "";
  const description = t("pWordProgress", { amount: cash(amount), limit: cash(limit), status });
  return <div className={`budget-list planning-progress ${className}`}>
    <div className="budget-label"><span>{cash(amount)} / {cash(limit)}</span><strong>{formatPercent(basisPoints, i18n.language)}</strong></div>
    <meter max={10000} value={Number(basisPoints > 10000n ? 10000n : basisPoints)} aria-label={description}/>
    {state && <div className="budget-alert"><Icon size={14} aria-hidden="true"/>{status}</div>}
  </div>;
}

export function PlanningHighlights({ user, org, currency }: { user: string; org: string; currency: Currency }) {
  const { t } = useTranslation();
  const summary = usePlanning<BudgetSummary>(user, org, `/budgets/summary?currency=${currency}`);
  const alerts = usePlanning<Alert[]>(user, org, `/alerts?currency=${currency}&status=unread&limit=3`);
  const cash = useCash(currency);
  if (expired(summary.error) || expired(alerts.error)) return <Navigate to="/login" replace state={{ expired: true }}/>;
  return <div className="overview-grid planning-highlights">
    <Panel><div className="panel-heading flow-heading"><h2>{t("pBudgets")}</h2><Link className="button compact" to="/finance/budgets">{t("viewAll")}</Link></div>
      {summary.isPending ? <Loading/> : summary.error ? <p role="alert" className="planning-feedback">{t("fFailed")}</p> :
        summary.data?.budgets.length ? <ul className="finance-list">{summary.data.budgets.slice(0, 3).map(row => <li key={row.id}>
          <strong>{row.name}<small>{t(budgetState[row.state])}</small></strong><span>{cash(row.spent)} / {cash(row.amount)}</span>
        </li>)}</ul> : <Empty title={t("fNone")}/>}
    </Panel>
    <Panel><div className="panel-heading flow-heading"><h2>{t("pAlerts")}</h2><Link className="button compact" to="/finance/alerts">{t("viewAll")}</Link></div>
      {alerts.isPending ? <Loading/> : alerts.error ? <p role="alert" className="planning-feedback">{t("fFailed")}</p> :
        alerts.data?.length ? <ul className="finance-list">{alerts.data.map(row => <li key={row.id}><strong>{t(row.kind)}</strong>{row.label}</li>)}</ul> :
          <Empty title={t("fNone")}/>}
    </Panel>
  </div>;
}

function Loading() {
  const { t } = useTranslation();
  return <div className="planning-skeleton" aria-busy="true" role="status"><span className="sr-only">{t("loading")}</span><i/><i/><i/></div>;
}

function PlanningTable({ columns, rows }: { columns: string[]; rows: ReactNode[][] }) {
  const { t } = useTranslation();
  if (!rows.length) return <Empty title={t("fNone")}/>;
  return <table className="planning-table">
    <thead><tr>{columns.map(column => <th scope="col" key={column}>{t(column)}</th>)}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={index}>{row.map((value, cell) => <td key={cell}>{value}</td>)}</tr>)}</tbody>
  </table>;
}

function moveMonth(month: string, step: number) {
  const day = new Date(`${month}-01T00:00:00Z`);
  day.setUTCMonth(day.getUTCMonth() + step);
  return day.toISOString().slice(0, 7);
}

type Detail = { type: "history" | "evolution"; id: string; title: string; currency: Currency };
const calendarLabels = { actual: "pActual", planned: "pPlanned", recurring: "pRecurring", goal: "pGoal" } as const;

export default function Planning({ page, user, org }: { page: PlanningPage; user: string; org: Organization }) {
  const { t, i18n } = useTranslation();
  const client = useQueryClient();
  const writable = org.role !== "member";
  const root = `/organizations/${org.id}/finance`;
  const [currency, setCurrency] = useState<Currency>("USD");
  const [archived, setArchived] = useState(false);
  const [offset, setOffset] = useState(0);
  const [days, setDays] = useState("30");
  const [month, setMonth] = useState(todayDate().slice(0, 7));
  const [source, setSource] = useState("");
  const [alertStatus, setAlertStatus] = useState("all");
  const [scenario, setScenario] = useState<string | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [detailOffset, setDetailOffset] = useState(0);
  const [event, setEvent] = useState<CalendarEvent | null>(null);
  const [editor, setEditor] = useState<PlanEdit | null>(null);
  const [notice, setNotice] = useState("");
  const search = `currency=${currency}&limit=${PAGE_SIZE}&offset=${offset}`;
  const archive = search + `&include_archived=${archived}`;
  const budgets = usePlanning<Budget[]>(user, org.id, page === "budgets" ? `/budgets?${archive}` : null);
  const summary = usePlanning<BudgetSummary>(user, org.id, page === "budgets" ? `/budgets/summary?currency=${currency}` : null);
  const categories = usePlanning<Category[]>(user, org.id, page === "budgets" ? "/categories?limit=100" : null);
  const goals = usePlanning<Goal[]>(user, org.id, page === "goals" ? `/goals?${archive}` : null);
  const movements = usePlanning<Movement[]>(user, org.id, page === "planning" ? `/planned-movements?${archive}` : null);
  const scenarios = usePlanning<Scenario[]>(user, org.id, page === "scenarios" ? `/scenarios?${archive}` : null);
  const projection = usePlanning<Projection>(user, org.id, page === "planning" || (page === "scenarios" && scenario) ?
    `/projections?currency=${currency}&days=${days}${scenario ? "&scenario_id=" + scenario : ""}` : null);
  const calendar = usePlanning<Calendar>(user, org.id, page === "calendar" ?
    `/calendar?month=${month}&${search}${source ? "&source=" + source : ""}` : null);
  const alerts = usePlanning<Alert[]>(user, org.id, page === "alerts" ? `/alerts?${search}&status=${alertStatus}` : null);
  const rules = usePlanning<AlertRule[]>(user, org.id, page === "alerts" ? "/alert-rules" : null);
  const history = usePlanning<Contribution[]>(user, org.id, detail?.type === "history" ?
    `/goals/${detail.id}/contributions?offset=${detailOffset}` : null);
  const evolution = usePlanning<Budget & { evolution: { month: string; spent: string }[] }>(user, org.id,
    detail?.type === "evolution" ? `/budgets/${detail.id}` : null);
  const action = useMutation({
    mutationFn: ({ path, method, body, key }: PlanWrite) => identityApi<{ created?: number }>(root + path, method, body, key),
    onSuccess: async result => {
      setEditor(null);
      setNotice(result?.created === undefined ? t("fSaved") : t("pAlertCount", { count: result.created }));
      await client.invalidateQueries({ queryKey: ["finance", user, org.id] });
    },
  });
  const queries = [budgets, summary, categories, goals, movements, scenarios, projection, calendar, alerts, rules, history, evolution];
  if ([...queries.map(query => query.error), action.error].some(expired)) return <Navigate to="/login" replace state={{ expired: true }}/>;
  const primary = { budgets, goals, planning: movements, scenarios, calendar, alerts }[page];
  const sourceItems = { budgets: budgets.data, goals: goals.data, planning: movements.data,
    scenarios: scenarios.data, calendar: calendar.data?.items, alerts: alerts.data }[page];
  const cash = (value: string, unit = currency) => formatAmount(value, unit, i18n.language);
  const date = (value: string) => displayDate(value, i18n.language);
  const labels = (values: string[]): [string, string][] => values.map(value => [value, t(value)]);
  const field = (name: string, label: string, value?: string, type?: Field["type"], options?: Field["options"], optional?: boolean, disabled?: boolean): Field =>
    ({ name, label, value, type, options, optional, disabled });
  const button = (label: string, onClick: () => void) => <button type="button" className="button compact" onClick={onClick}>{t(label)}</button>;
  const open = (edit: PlanEdit) => { action.reset(); setNotice(""); setEditor(edit); };
  const confirm = (path: string, method = "DELETE", body?: object, title = "fArchive", hint?: string) =>
    open({ path, method, body, title, hint });
  const base = (row?: Plan) => [
    field("name", "fName", row?.name), field("description", "fDetails", row?.description, "text", undefined, true),
    field("currency", "currency", row?.currency ?? currency, undefined, labels(unitOptions), false, page === "goals" && !!row),
  ];
  const showDetail = (type: Detail["type"], row: Plan) => {
    setDetailOffset(0);
    setDetail({ type, id: row.id, title: row.name, currency: row.currency });
  };
  function editBudget(row?: Budget) {
    const values: [string, string][] = [["", t("category")], ...(categories.data ?? [])
      .filter(item => item.direction === "expense" && !item.archived).map(item => [item.id, item.name] as [string, string])];
    open({ path: "/budgets" + (row ? "/" + row.id : ""), method: row ? "PUT" : "POST",
      title: "pBudget", hint: "pPeriodNote", fields: [
        ...base(row), field("category_id", "category", row?.category_id, undefined, values),
        field("amount", "pLimit", row?.amount, "amount"),
        field("period", "pPeriod", row?.period ?? "monthly", undefined, labels(["monthly", "quarterly", "annual", "custom"])),
        field("start_date", "fStart", row?.start_date ?? todayDate().slice(0, 7) + "-01", "date"),
        field("end_date", "fEnd", row?.period === "custom" ? row.end_date : "", "date", undefined, true),
      ] });
  }
  function editGoal(row?: Goal) {
    open({ path: "/goals" + (row ? "/" + row.id : ""), method: row ? "PUT" : "POST", title: "pGoal", fields: [
      ...base(row), field("amount", "pTarget", row?.amount, "amount"),
      field("due_date", "pDue", row?.due_date, "date"),
      field("priority", "pPriority", row?.priority ?? "medium", undefined, labels(["low", "medium", "high"])),
    ] });
  }
  function editScenario(row?: Scenario) {
    open({ path: "/scenarios" + (row ? "/" + row.id : ""), method: row ? "PUT" : "POST",
      title: "pScenario", hint: "pBpsNote", adjustments: row?.adjustments ?? [], fields: [
        ...base(row), field("income_bps", "pIncomeBps", String(row?.income_bps ?? 0), "integer"),
        field("expense_bps", "pExpenseBps", String(row?.expense_bps ?? 0), "integer"),
      ] });
  }
  function addMovement() {
    open({ path: "/planned-movements", method: "POST", title: "pPlanned", hint: "pPlannedNote", fields: [
      ...base(), field("direction", "direction", "income", undefined, labels(["income", "expense"])),
      field("amount", "amount", "", "amount"), field("event_date", "date", "", "date"),
    ] });
  }
  function editRule(row?: AlertRule) {
    open({ path: "/alert-rules" + (row ? "/" + row.id : ""), method: row ? "PUT" : "POST",
      title: "pAlertRule", hint: "pThresholdNote", fields: [
        field("kind", "pKind", row?.kind ?? "budget_near", undefined, labels(alertKinds), false, !!row),
        field("currency", "currency", row?.currency ?? currency, undefined, labels(unitOptions), false, !!row),
        field("threshold", "pThreshold", row?.threshold ?? "80", "amount"),
        field("active", "pEnabled", String(row?.active ?? true), "boolean", [["true", t("pEnabled")], ["false", t("pDisabled")]]),
      ] });
  }
  const create = { budgets: editBudget, goals: editGoal, planning: addMovement, scenarios: editScenario, alerts: editRule, calendar: undefined }[page];
  const createLabel = { budgets: "pBudget", goals: "pGoal", planning: "pPlanned", scenarios: "pScenario", alerts: "pAlertRule", calendar: "" }[page];
  const list = (items: ReactNode[]) => items.length ? <ul className="finance-list">{items}</ul> : <Empty title={t("fNone")}/>;
  const next = page === "calendar" ? calendar.data?.more : sourceItems?.length === PAGE_SIZE;

  return <>
    <div className="page-heading"><div><h1>{t(planningPages[page])}</h1><p>{org.name} · {t(org.role)}{!writable ? " · " + t("fReadOnly") : ""}</p></div>
      {writable && create && <button className="button primary" disabled={page === "budgets" && categories.isPending} onClick={() => create()}>{t("fNew")} · {t(createLabel)}</button>}
    </div>
    <div className="planning-toolbar">
      <label>{t("currency")}<select value={currency} onChange={e => {
        setCurrency(e.target.value as Currency); setOffset(0); setScenario(null);
      }}>{unitOptions.map(unit => <option key={unit}>{unit}</option>)}</select></label>
      {(page === "planning" || page === "scenarios") && <label>{t("pHorizon")}<select value={days} onChange={e => setDays(e.target.value)}>
        {[30, 60, 90].map(value => <option key={value}>{value}</option>)}</select></label>}
      {page !== "calendar" && page !== "alerts" && <label className="planning-check"><input type="checkbox" checked={archived} onChange={e => { setArchived(e.target.checked); setOffset(0); }}/>{t("pArchived")}</label>}
      {page === "alerts" && <label>{t("statusLabel")}<select value={alertStatus} onChange={e => { setAlertStatus(e.target.value); setOffset(0); }}>
        <option value="all">{t("fAll")}</option><option value="unread">{t("pUnread")}</option><option value="read">{t("pRead")}</option></select></label>}
      {page === "calendar" && <>
        {button("pPreviousMonth", () => { setMonth(moveMonth(month, -1)); setOffset(0); })}
        <label>{t("pMonth")}<input type="month" min="1900-01" max="8999-12" value={month}
          onChange={e => { if (e.target.value) setMonth(e.target.value); setOffset(0); }}/></label>
        {button("pNextMonth", () => { setMonth(moveMonth(month, 1)); setOffset(0); })}
        <label>{t("pSource")}<select value={source} onChange={e => { setSource(e.target.value); setOffset(0); }}><option value="">{t("fAll")}</option>
          {Object.entries(calendarLabels).map(([id, key]) => <option key={id} value={id}>{t(key)}</option>)}</select></label>
      </>}
    </div>
    <p role="status" className="positive planning-feedback">{notice}</p>
    {[summary.error, categories.error, primary.error, projection.error, rules.error].some(Boolean) &&
      <p role="alert" className="form-error">{t("fFailed")} {button("retry", () => { void client.invalidateQueries({ queryKey: ["finance", user, org.id] }); })}</p>}
    {summary.data && page === "budgets" && <div className="metrics planning-metrics">
      {([["pPlannedTotal", "planned"], ["pSpent", "spent"], ["pRemaining", "remaining"], ["pExcess", "excess"]] as const).map(([label, key]) =>
        <Panel className="metric" key={key}><h2>{t(label)}</h2><div className="metric-value">{cash(summary.data?.[key] ?? "0")}</div></Panel>)}
    </div>}
    {projection.data && (page === "planning" || page === "scenarios") && <Suspense fallback={<Loading/>}>
      <ProjectionView data={projection.data}/>
    </Suspense>}
    {(primary.isPending || (page === "planning" && projection.isPending) || (page === "scenarios" && !!scenario && projection.isPending)) && <Loading/>}
    {page === "planning" && <p className="planning-feedback">{t("pPlannedNote")}</p>}
    {page === "alerts" && <div className="planning-feedback"><p>{t("pEvaluateNote")}</p>
      {writable && button("pEvaluate", () => confirm(`/alerts/evaluate?currency=${currency}`, "POST", undefined, "pEvaluate", "pEvaluateNote"))}</div>}
    {page === "budgets" && budgets.data && <div className="planning-cards">
      {!budgets.data.length && <Empty title={t("fNone")}/>}
      {budgets.data.map(row => <Panel className="planning-card" key={row.id}>
        <div className="planning-card-title"><div><h2>{row.name}</h2><p>{date(row.start_date)} – {date(row.end_date)} · {t(row.period)}{row.archived ? " · " + t("archived") : ""}</p></div></div>
        {row.description && <p>{row.description}</p>}
        <Progress amount={row.spent} limit={row.amount} currency={row.currency} state={row.state}/>
        <p>{t(row.state === "over" ? "pExcess" : "pRemaining")} <strong>{cash(row.state === "over" ? row.excess : row.remaining, row.currency)}</strong></p>
        <div className="finance-actions">{button("pEvolution", () => showDetail("evolution", row))}
          {writable && !row.archived && <>{button("edit", () => editBudget(row))}{button("fArchive", () => confirm(`/budgets/${row.id}`))}</>}</div>
      </Panel>)}
    </div>}
    {page === "goals" && goals.data && <div className="planning-cards">
      {!goals.data.length && <Empty title={t("fNone")}/>}
      {goals.data.map(row => <Panel className="planning-card" key={row.id}>
        <div className="planning-card-title"><div><h2>{row.name}</h2><p>{t("pDue")} {date(row.due_date)} · {t(row.priority)} · {t(row.status)}</p></div></div>
        {row.description && <p>{row.description}</p>}
        <Progress amount={row.saved} limit={row.amount} currency={row.currency}/>
        <div className="finance-actions">{button("pHistory", () => showDetail("history", row))}
          {writable && row.status !== "archived" && <>
            {button("edit", () => editGoal(row))}
            {row.status === "active" && button("pContribute", () => open({ path: `/goals/${row.id}/contributions`,
              method: "POST", title: "pContribute", hint: "pContributionNote",
              fields: [field("amount", "amount", "", "amount"), field("contribution_date", "date", todayDate(), "date"),
                field("note", "fNotes", "", "text", undefined, true)] }))}
            {row.status !== "completed" && button(row.status === "paused" ? "fResume" : "fPause", () => confirm(
              `/goals/${row.id}`, "PATCH", { status: row.status === "paused" ? "active" : "paused" }, row.status === "paused" ? "fResume" : "fPause",
            ))}
            {button("fArchive", () => confirm(`/goals/${row.id}`))}
          </>}
        </div>
      </Panel>)}
    </div>}
    {page === "planning" && movements.data && <Panel>{list(movements.data.map(row => <li key={row.id}>
      <span><strong>{row.name}</strong><small>{date(row.date)} · {t(row.direction)} · {t(row.archived ? "archived" : "pPlanned")}</small></span>
      <strong>{cash(row.amount, row.currency)}</strong>
      {writable && !row.archived && button("fArchive", () => confirm(`/planned-movements/${row.id}`))}
    </li>))}</Panel>}
    {page === "scenarios" && scenarios.data && <Panel>{list(scenarios.data.map(row => <li key={row.id}>
      <span><strong>{row.name}</strong><small>{t(row.archived ? "archived" : "pAlternative")}</small><small>{row.description}</small></span>
      <span className="finance-actions">{!row.archived && button("pCompare", () => setScenario(row.id))}
        {writable && !row.archived && <>{button("edit", () => editScenario(row))}{button("fArchive", () => { setScenario(null); confirm(`/scenarios/${row.id}`); })}</>}</span>
    </li>))}</Panel>}
    {page === "calendar" && calendar.data && <CalendarGrid month={month} events={calendar.data.items} onSelect={setEvent}/>}
    {page === "alerts" && alerts.data && <>
      <Panel><div className="panel-heading"><h2>{t("pAlerts")}</h2></div>{list(alerts.data.map(row => <li key={row.id}>
        <span><strong>{t(row.kind)}</strong><small>{row.label} · {date(row.created_at)} · {t(row.read_at ? "pRead" : "pUnread")}</small></span>
        {writable && !row.read_at && button("pMarkRead", () => confirm(`/alerts/${row.id}/read`, "POST", undefined, "pMarkRead"))}
      </li>))}</Panel>
      {rules.data && <Panel className="planning-highlights"><div className="panel-heading"><h2>{t("pAlertRule")}</h2></div>
        {list(rules.data.filter(row => row.currency === currency).map(row => <li key={row.id}>
          <span><strong>{t(row.kind)}</strong><small>{t(row.active ? "pEnabled" : "pDisabled")} · {row.threshold}</small></span>
          {writable && button("edit", () => editRule(row))}
        </li>))}
      </Panel>}
    </>}
    {(offset > 0 || next) && <div className="pagination">
      {offset > 0 && button("previous", () => setOffset(offset - PAGE_SIZE))}
      {next && button("next", () => setOffset(offset + PAGE_SIZE))}
    </div>}
    {detail && <Modal title={detail.title} closeLabel={t("cancel")} onClose={() => setDetail(null)}>
      <div className="planning-card">
        <h3>{t(detail.type === "history" ? "pHistory" : "pEvolution")}</h3>
        {(history.error || evolution.error) && <p role="alert">{t("fFailed")}</p>}
        {(detail.type === "history" ? history.isPending : evolution.isPending) ? <Loading/> :
          detail.type === "history" ? <PlanningTable columns={["date", "amount", "fNotes"]}
            rows={(history.data ?? []).map(row => [date(row.date), cash(row.amount, detail.currency), row.note])}/> :
            <PlanningTable columns={["pMonth", "pSpent"]}
              rows={(evolution.data?.evolution ?? []).map(row => [row.month.slice(0, 7), cash(row.spent, detail.currency)])}/>}
        {detail.type === "history" && <div className="finance-actions">
          {detailOffset > 0 && button("previous", () => setDetailOffset(value => value - PAGE_SIZE))}
          {history.data?.length === PAGE_SIZE && button("next", () => setDetailOffset(value => value + PAGE_SIZE))}
        </div>}
      </div>
    </Modal>}
    {event && <Modal title={t("pDetails")} closeLabel={t("cancel")} onClose={() => setEvent(null)}>
      <div className="planning-card"><h3>{event.label}</h3><p>{date(event.date)} · {t(calendarLabels[event.source])}</p>
        <p>{t(event.direction === "goal" ? "pGoal" : event.direction)} · <strong>{cash(event.amount)}</strong></p></div>
    </Modal>}
    {editor && <PlanningEditor editor={editor} error={action.error} busy={action.isPending} close={() => {
      if (!action.isPending) setEditor(null);
    }} save={value => action.mutate(value)}/>}
  </>;
}

function CalendarGrid({ month, events, onSelect }: {
  month: string; events: CalendarEvent[]; onSelect: (event: CalendarEvent) => void;
}) {
  const { t, i18n } = useTranslation();
  const first = new Date(`${month}-01T00:00:00Z`);
  const last = new Date(`${moveMonth(month, 1)}-01T00:00:00Z`);
  last.setUTCDate(0);
  const weekdays = new Intl.DateTimeFormat(i18n.language, { weekday: "short", timeZone: "UTC" });
  const byDate = new Map<string, CalendarEvent[]>();
  for (const event of events) byDate.set(event.date, [...(byDate.get(event.date) ?? []), event]);
  const days = Array.from({ length: last.getUTCDate() }, (_, index) => index + 1);
  return <Panel><div className="planning-calendar">
    {days.slice(0, 7).map(index => <div aria-hidden="true" className="planning-weekday" key={index}>
      {weekdays.format(new Date(Date.UTC(2024, 0, index + 6)))}
    </div>)}
    {Array.from({ length: first.getUTCDay() }, (_, index) => <span className="planning-calendar-empty" key={`empty-${index}`}/>)}
    {days.map(day => {
      const date = `${month}-${String(day).padStart(2, "0")}`;
      return <section className="planning-day" aria-label={displayDate(date, i18n.language)} key={day}>
        <strong>{day}</strong>{(byDate.get(date) ?? []).map((event, index) =>
          <button type="button" key={index} className={`planning-event ${event.source}`} onClick={() => onSelect(event)}>
            <small>{t(calendarLabels[event.source])}</small>{event.label}
          </button>)}
      </section>;
    })}
  </div>{events.length === 0 && <Empty title={t("fNone")}/>}</Panel>;
}
