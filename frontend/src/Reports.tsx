import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import { Download, FileChartColumn } from "lucide-react";
import { Navigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { formatAmount, formatPercent, minorUnits, type Account, type Category, type Currency } from "./financeData";
import { ApiError, identityApi, identityResponse, type Organization } from "./identityApi";
import type { Scenario } from "./planningData";
import { defaultReport, downloadBlob, periodRange, reportKinds, type ExportFormat, type ExportRecord, type Report, type ReportFilter, type ReportKind, type SavedReport } from "./reportData";
import { reportColumns, reportLabels, reportStatus } from "./reportText";
import { Empty, Modal, Panel } from "./ui";

const Chart = lazy(() => import("./ReportChart"));
const pageSize = 20;
const units = ["USD", "BRL", "EUR"];
const formats: ExportFormat[] = ["pdf", "xlsx", "csv"];

function issue(error: unknown) {
  if (!(error instanceof ApiError)) return "fFailed";
  return ({ 403: "rDenied", 409: "rConflict", 413: "rTooLarge", 422: "rInvalid", 429: "rTooMany" } as Record<number, string>)[error.status] ?? "fFailed";
}

function Loading() {
  const { t } = useTranslation();
  return <div className="planning-skeleton" role="status" aria-busy="true"><span className="sr-only">{t("rWorking")}</span><i/><i/><i/></div>;
}

export default function Reports({ org, user }: { org: Organization; user: string }) {
  const { t, i18n } = useTranslation();
  const client = useQueryClient();
  const writable = org.role !== "member";
  const root = `/organizations/${org.id}/finance`;
  const path = root + "/reports";
  const baseKey = ["finance", user, org.id, "reports"];
  const [draft, setDraft] = useState(defaultReport);
  const [current, setCurrent] = useState<ReportFilter | null>(null);
  const [mode, setMode] = useState("custom");
  const [reference, setReference] = useState(defaultReport().end);
  const [offset, setOffset] = useState(0);
  const [historyOffset, setHistoryOffset] = useState(0);
  const [savedId, setSavedId] = useState("");
  const [saveDialog, setSaveDialog] = useState<"new" | "update" | null>(null);
  const [notice, setNotice] = useState("");

  const directories = useQuery({
    queryKey: [...baseKey, "directories"], retry: false, queryFn: async () => {
      const [accounts, categories] = await Promise.all([
        identityApi<Account[]>(root + "/accounts?limit=100"), identityApi<Category[]>(root + "/categories?limit=100"),
      ]);
      return { accounts, categories };
    },
  });
  const scenarios = useQuery({
    queryKey: [...baseKey, "scenarios", draft.currency], enabled: draft.kind === "planning", retry: false,
    queryFn: () => identityApi<Scenario[]>(root + "/scenarios?limit=100&currency=" + draft.currency),
  });
  const saved = useQuery({ queryKey: [...baseKey, "saved"], retry: false,
    queryFn: () => identityApi<SavedReport[]>(path + "/saved?limit=100") });
  const history = useQuery({ queryKey: [...baseKey, "history", historyOffset], retry: false, enabled: writable,
    queryFn: () => identityApi<ExportRecord[]>(path + "/history?offset=" + historyOffset) });
  const result = useQuery({
    queryKey: [...baseKey, "preview", current, offset], enabled: current !== null, retry: false,
    queryFn: () => identityApi<Report>(path + "/query?offset=" + offset, "POST", current ?? undefined),
  });
  const download = useMutation({
    mutationFn: async (format: ExportFormat) => {
      if (!current || !result.data) return;
      const response = await identityResponse(path + "/export", "POST", {
        filters: current, format, revision: result.data.revision, locale: i18n.language === "pt-BR" ? "pt-BR" : "en-US",
      });
      downloadBlob(await response.blob(), `finora-${current.kind.replace(/_/g, "-")}-${result.data.start}.${format}`);
    },
    onSuccess: async () => { setNotice(t("rGenerated")); await client.invalidateQueries({ queryKey: [...baseKey, "history"] }); },
    onError: async () => { await client.invalidateQueries({ queryKey: [...baseKey, "history"] }); },
  });
  const persist = useMutation({
    mutationFn: ({ name, filters, id }: { name: string; filters: ReportFilter; id?: string }) =>
      identityApi<SavedReport>(path + "/saved" + (id ? "/" + id : ""), id ? "PUT" : "POST", { name, filters }, id ? undefined : crypto.randomUUID()),
    onSuccess: async item => {
      setSavedId(item.id); setSaveDialog(null); setNotice(t("rSavedOk"));
      await client.invalidateQueries({ queryKey: [...baseKey, "saved"] });
    },
  });
  const error = result.error ?? directories.error ?? scenarios.error ?? saved.error ?? history.error ?? download.error;
  if ([error, persist.error].some(item => item instanceof ApiError && item.status === 401)) return <Navigate to="/login" replace state={{expired: true}}/>;
  const selected = saved.data?.find(item => item.id === savedId);
  const selectedPlan = draft.kind === "planning";
  const accountFilter = !["budgets", "goals", "planning"].includes(draft.kind);
  const categoryFilter = !["transfers", "goals", "planning"].includes(draft.kind);
  const directionFilter = !["transfers", "categories", "budgets", "goals", "planning"].includes(draft.kind);
  const detailsStatus = draft.kind === "transactions" || draft.kind === "transfers";
  const busy = result.isFetching || download.isPending || persist.isPending;
  function patch(update: Partial<ReportFilter>) { setDraft(value => ({ ...value, ...update })); }
  function normalized() {
    const [start, end] = !selectedPlan && mode !== "custom" ?
      periodRange(reference, mode as "month" | "quarter" | "year") : [draft.start, draft.end];
    return {
      ...draft, start, end, account_id: accountFilter ? draft.account_id || null : null,
      category_id: categoryFilter ? draft.category_id || null : null, direction: directionFilter ? draft.direction || null : null,
      status: detailsStatus ? draft.status : "posted",
      compare: selectedPlan ? "none" : draft.compare,
      compare_start: !selectedPlan && draft.compare === "custom" ? draft.compare_start || null : null,
      compare_end: !selectedPlan && draft.compare === "custom" ? draft.compare_end || null : null,
      scenario_id: selectedPlan ? draft.scenario_id || null : null,
    };
  }
  const select = (label: string, value: string, onChange: (next: string) => void, items: [string, string][]) =>
    <label>{t(label)}<select value={value} onChange={event => onChange(event.target.value)}>{items.map(([key, name]) =>
      <option key={key} value={key}>{name}</option>)}</select></label>;
  const date = (label: string, value: string, onChange: (next: string) => void) =>
    <label>{t(label)}<input type="date" min="1901-01-01" max="8998-12-31" value={value} required onChange={event => onChange(event.target.value)}/></label>;
  const iso = (value: string) => new Intl.DateTimeFormat(i18n.language, {dateStyle: "medium", timeZone: "UTC"}).format(new Date(value));

  return <>
    <div className="page-heading"><div><h1>{t("rCenter")}</h1><p>{org.name} · {t("rIntro")}</p></div><FileChartColumn size={29} aria-hidden="true"/></div>
    <Panel><form className="report-form" onSubmit={event => {
      event.preventDefault();
      const filters = normalized();
      setNotice(""); setOffset(0);
      if (offset === 0 && JSON.stringify(filters) === JSON.stringify(current)) void result.refetch();
      else setCurrent(filters);
    }}>
      <div className="report-fields">
        {select("rType", draft.kind, value => patch({kind: value as ReportKind, category_id: null, direction: null}), reportKinds.map(key => [key, t(reportLabels[key])]))}
        {select("currency", draft.currency, value => patch({currency: value as Currency, account_id: null, scenario_id: null}), units.map(unit => [unit, unit]))}
        {selectedPlan ? <>
          {select("pHorizon", String(draft.horizon), value => patch({horizon: Number(value)}), [30, 60, 90].map(days => [String(days), t("days", {count: days})]))}
          {select("pScenario", draft.scenario_id ?? "", value => patch({scenario_id: value}), [["", t("pBase")], ...(scenarios.data ?? []).map((row): [string, string] => [row.id, row.name])])}
        </> : <>
          {select("rRange", mode, setMode, [["custom", t("rCustom")], ["month", t("rMonth")], ["quarter", t("rQuarter")], ["year", t("rYear")]])}
          {mode === "custom" ? <>{date("fStart", draft.start, value => patch({start: value}))}{date("fEnd", draft.end, value => patch({end: value}))}</> :
            date("rReference", reference, setReference)}
          {accountFilter && select("fAccount", draft.account_id ?? "", value => patch({account_id: value}), [["", t("fAll")], ...(directories.data?.accounts ?? []).filter(row => row.currency === draft.currency).map((row): [string, string] => [row.id, row.name])])}
          {categoryFilter && select("category", draft.category_id ?? "", value => patch({category_id: value}), [["", t("fAll")], ...(directories.data?.categories ?? []).filter(row => !(draft.kind === "categories" || draft.kind === "budgets") || row.direction === "expense").map((row): [string, string] => [row.id, row.name])])}
          {directionFilter && select("direction", draft.direction ?? "", value => patch({direction: value}), [["", t("fAll")], ["income", t("income")], ["expense", t("expense")]])}
          {detailsStatus && select("rStatus", draft.status, value => patch({status: value}), [["posted", t("rPosted")], ["cancelled", t("fCancelled")], ["all", t("fAll")]])}
          {select("rComparison", draft.compare, value => patch({compare: value}), [["none", t("rNoComparison")], ["previous", t("rPrevious")], ["year", t("rYearBefore")], ["custom", t("rCustom")]])}
          {draft.compare === "custom" && <>{date("rCompareStart", draft.compare_start ?? "", value => patch({compare_start: value}))}
            {date("rCompareEnd", draft.compare_end ?? "", value => patch({compare_end: value}))}</>}
        </>}
      </div>
      <div className="report-actions">
        <button className="button primary" disabled={busy}>{t("rRun")}</button>
        {writable && <button type="button" className="button" disabled={busy} onClick={() => { persist.reset(); setSaveDialog("new"); }}>{t("rSave")}</button>}
        {writable && selected && <button type="button" className="button" disabled={busy} onClick={() => { persist.reset(); setSaveDialog("update"); }}>{t("rUpdate")}</button>}
      </div>
      {select("rSaved", savedId, value => {
        setSavedId(value);
        const item = saved.data?.find(row => row.id === value);
        if (item) { setDraft(item.filters); setMode("custom"); }
      }, [["", t("rMissing")], ...(saved.data ?? []).map((row): [string, string] => [row.id, row.name])])}
    </form></Panel>
    <p className="positive report-feedback" role="status">{notice}</p>
    {!!error && <p className="form-error" role="alert">{t(issue(error))}</p>}
    {current === null ? <Empty title={t("rNoData")}/> : result.isPending && !result.error ? <Loading/> : result.data && <>
      <div className="page-heading report-preview-header"><div><h2>{t("rPreview")} · {t(reportLabels[result.data.kind])}</h2>
        <p>{iso(result.data.start)} – {iso(result.data.end)} · {result.data.currency} · {t(result.data.source === "actual" ? "rActual" : result.data.source === "projected" ? "rProjected" : "rHypothetical")}</p>
      </div>{writable && <div className="report-actions">{formats.map(format => <button key={format} className="button" disabled={busy} onClick={() => {
        setNotice(""); download.mutate(format);
      }}><Download size={15} aria-hidden="true"/>{t("rExport")} {format.toUpperCase()}</button>)}</div>}</div>
      <ReportResult report={result.data}/>
      <div className="pagination">
        {offset > 0 && <button className="button" disabled={busy} onClick={() => setOffset(offset - pageSize)}>{t("previous")}</button>}
        {result.data.more && <button className="button" disabled={busy} onClick={() => setOffset(offset + pageSize)}>{t("next")}</button>}
      </div>
    </>}
    {download.isPending && <p role="status">{t("rWorking")}</p>}
    {writable && <Panel className="report-history">
      <div className="panel-heading"><h2>{t("rHistory")}</h2></div>
      {history.isPending ? <Loading/> : history.data?.length ? <ul className="finance-list">{history.data.map(row => <li key={row.id}>
        <span><strong>{t(reportLabels[row.kind])} · {row.format.toUpperCase()}</strong><small>{iso(row.created_at)} · {row.filters.currency}</small></span>
        <span>{t(reportStatus[row.status] ?? row.status)}</span></li>)}</ul> : <Empty title={t("rEmpty")}/>}
      {(historyOffset > 0 || history.data?.length === pageSize) && <div className="pagination">
        {historyOffset > 0 && <button className="button" onClick={() => setHistoryOffset(historyOffset - pageSize)}>{t("previous")}</button>}
        {history.data?.length === pageSize && <button className="button" onClick={() => setHistoryOffset(historyOffset + pageSize)}>{t("next")}</button>}
      </div>}
    </Panel>}
    {saveDialog && <Modal title={t(saveDialog === "new" ? "rSave" : "rUpdate")} closeLabel={t("cancel")} onClose={() => { if (!persist.isPending) setSaveDialog(null); }}>
      <form className="transaction-form" onSubmit={event => {
        event.preventDefault(); const form = new FormData(event.currentTarget);
        persist.mutate({ name: String(form.get("name")), filters: normalized(), id: saveDialog === "update" ? selected?.id : undefined });
      }}>
        <label>{t("rName")}<input name="name" maxLength={100} defaultValue={saveDialog === "update" ? selected?.name : ""} required/></label>
        {persist.error && <p role="alert">{t(issue(persist.error))}</p>}
        <button className="button primary" disabled={persist.isPending}>{t("fSave")}</button>
      </form>
    </Modal>}
  </>;
}

function ReportResult({ report }: { report: Report }) {
  const { t, i18n } = useTranslation();
  const label = (key: string) => t(reportColumns[key] ?? key);
  const cash = (value: string | null) => value === null ? "—" : formatAmount(value, report.currency, i18n.language);
  const percent = (value: string | null) => value === null ? "—" : formatPercent(minorUnits(value), i18n.language);
  return <div className="report-result">
    <p>{t(report.source === "actual" ? "rCashNote" : "rPlanNote")}</p>
    <div className="metrics">{report.metrics.map(metric => <Panel className="metric" key={metric.key}>
      <h3>{label(metric.key)}</h3><div className="metric-value">{cash(metric.value)}</div>
      {report.comparison && <div className="metric-note">
        <p>{t("rComparison")} {cash(metric.previous)}</p><p>{t("rChange")} {cash(metric.delta)} · {percent(metric.percent)}</p>
        {metric.percent === null && <p>{t("rBaseline")}</p>}
      </div>}
    </Panel>)}</div>
    {report.comparison && <p className="metric-note">{t("rComparison")} {report.comparison.join(" – ")}</p>}
    {report.trend.length > 0 && <Suspense fallback={<Loading/>}><Chart report={report}/></Suspense>}
    <Panel>{report.rows.length ? <div className="report-table"><table>
      <thead><tr>{report.columns.map(column => <th scope="col" key={column.key}>{label(column.key)}</th>)}</tr></thead>
      <tbody>{report.rows.map((row, index) => <tr key={index}>{report.columns.map((column, position) => {
        const value = row[position];
        const text = column.type === "money" ? cash(value) : column.type === "percent" ? percent(value) :
          !value ? "—" : column.key === "direction" ? t(value) : column.key === "status" ? t(reportStatus[value] ?? value) : value;
        return <td key={column.key}>{text}</td>;
      })}</tr>)}</tbody>
    </table></div> : <Empty title={t("rEmpty")}/>}</Panel>
    <p className="metric-note">{t("rWorkbook")}</p>
  </div>;
}
