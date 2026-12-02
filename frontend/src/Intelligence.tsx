import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Bot, Copy, Pencil, Plus, Send, Trash2 } from "lucide-react";
import { ApiError, identityApi } from "./identityApi";
import { formatAmount, type Currency } from "./financeData";
import type { Report, ReportKind } from "./reportData";
import { reportColumns, reportLabels, reportStatus } from "./reportText";
import { Empty, Modal, Panel } from "./ui";

const Chart = lazy(() => import("./ReportChart"));
const page = 20;
const suggestions = ["aiExample1", "aiExample2", "aiExample3", "aiExample4", "aiExample5", "aiExample6"];
const columns = { ...reportColumns, balance: "aiBalance", count: "aiCount" } as Record<string, string>;
const sources = { ...reportLabels, balance: "aiBalance", alerts: "aiAlerts" } as Record<string, string>;
const notices: Record<string, string> = { out_of_scope: "aiScope", clarify: "aiClarify", no_data: "aiNoData" };
const findings: Record<string, string> = {
  net_increased: "aiNetUp", net_decreased: "aiNetDown", net_steady: "aiNetFlat",
  budget_near: "aiBudgetNear", goal_low: "aiGoalLow", liquidity_risk: "aiLiquidity",
  unusual_threshold: "aiUnusual", unusual_none: "aiUnusualNone",
  cash_trend_up: "aiTrendUp", cash_trend_down: "aiTrendDown", cash_trend_flat: "aiTrendFlat",
};
const steps: Record<string, string> = {
  ...findings, review_source: "aiReview", compare_periods: "aiCompare", budget_near: "aiBudgetStep",
  goal_low: "aiGoalStep", liquidity_risk: "aiLiquidityStep", unusual_threshold: "aiUnusualStep",
  unusual_none: "aiReview", net_increased: "aiCompare", net_decreased: "aiCompare", net_steady: "aiCompare",
  cash_trend_up: "aiCompare", cash_trend_down: "aiCompare", cash_trend_flat: "aiCompare",
};

type Answer = Pick<Report, "currency" | "comparison" | "metrics" | "columns" | "rows"> & {
  kind: ReportKind | "balance" | "alerts" | null; start: string | null; end: string | null; as_of: string;
  basis: string; status: string; interpretation: string | null; suggestion: string | null; partial: boolean;
};
type Conversation = { id: string; title: string };
type Message = { id: string; question: string; answer: Answer; inference: string };
type Availability = { enabled: boolean; available: boolean };

function inlineMarkdown(value: string) {
  return value.split(/(\*\*[^*\n]+\*\*|\x60[^\x60\n]+\x60)/g).map((part, index) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? <strong key={index}>{part.slice(2, -2)}</strong> :
      /^`[^`\n]+`$/.test(part) ?
        <code key={index}>{part.slice(1, -1)}</code> : part,
  );
}

function ResponseCard({ message }: { message: Message }) {
  const { t, i18n } = useTranslation();
  const { answer } = message;
  const content = useRef<HTMLDivElement>(null);
  const [copied, setCopied] = useState("");
  const [showChart, setShowChart] = useState(false);
  const money = (value: string) => formatAmount(value, answer.currency, i18n.language);
  const date = (value: string, monthly = false) => new Intl.DateTimeFormat(i18n.language, {
    year: "numeric", month: "short", ...(monthly ? {} : { day: "numeric" }), timeZone: "UTC",
  }).format(new Date(value + "T00:00:00Z"));
  const chart = answer.kind === "cash_flow" || answer.kind === "planning";
  const kindLabel = answer.kind ? sources[answer.kind] : undefined;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(content.current?.innerText ?? "");
      setCopied("aiCopied");
    } catch {
      setCopied("aiCopyFailed");
    }
  };
  return <article className="intelligence-turn">
    <p className="intelligence-question">{inlineMarkdown(message.question)}</p>
    <Panel>
      <div ref={content}>
        <h3><Bot size={18} aria-hidden="true"/> {t("aiTitle")}</h3>
        {notices[answer.status] && <p>{t(notices[answer.status])}</p>}
        {answer.status === "grounded" && <>
          <h4>{t("aiFact")}</h4>
          {!!answer.metrics.length && <dl className="intelligence-metrics">{answer.metrics.map(metric =>
            <div key={metric.key}><dt>{t(columns[metric.key] ?? metric.key)}</dt>
              <dd>{money(metric.value)}</dd>
              {metric.delta !== null && <small>{money(metric.delta)}{metric.percent !== null ? " · " + metric.percent + "%" : ""}</small>}
            </div>)}</dl>}
          {answer.interpretation && findings[answer.interpretation] && <p><strong>{t("aiInterpretation")}</strong> {t(findings[answer.interpretation])}</p>}
          {answer.suggestion && steps[answer.suggestion] && <p><strong>{t("aiSuggestion")}</strong> {t(steps[answer.suggestion])}</p>}
          {["timeout", "invalid_output", "context_limit", "unavailable"].includes(message.inference) && <p>{t("aiFallback")}</p>}
          {!!answer.rows.length && <div className="report-table" tabIndex={0} role="region" aria-label={t(kindLabel ?? "aiFact")}>
            <table><thead><tr>{answer.columns.map(column => <th key={column.key} scope="col">{t(columns[column.key] ?? column.key)}</th>)}</tr></thead>
              <tbody>{answer.rows.map((row, index) => <tr key={index}>{answer.columns.map((column, position) => {
                const value = row[position];
                return <td key={column.key}>{value == null ? "—" : column.type === "money" ? money(value) :
                  column.type === "date" ? date(value, column.key === "month") : column.type === "percent" ? value + "%" :
                  column.key === "direction" ? t(value) : column.key === "status" ? t(reportStatus[value] ?? value) : value}</td>;
              })}</tr>)}</tbody>
            </table>
          </div>}
          {answer.partial && <p>{t("aiPartial")}</p>}
        </>}
        {kindLabel && answer.start && answer.end && <details className="intelligence-source" open>
          <summary>{t("aiSources")}</summary>
          <p>{t(kindLabel)} · {date(answer.start)} – {date(answer.end)} · {answer.currency} · {t(answer.basis === "actual" ? "rActual" : "rProjected")}</p>
          <p>{t("aiAsOf")} · {date(answer.as_of)}</p>
          {answer.comparison && <p>{t("aiPrevious")} · {answer.comparison.map(value => date(value)).join(" – ")}</p>}
        </details>}
      </div>
      {chart && answer.status === "grounded" && !!answer.rows.length && <details className="intelligence-source" onToggle={event => setShowChart(event.currentTarget.open)}>
        <summary>{t(answer.kind === "planning" ? "pForecast" : "cashFlow")}</summary>
        {showChart && <Suspense fallback={<p role="status">{t("aiWorking")}</p>}><Chart report={{
          ...answer, kind: answer.kind === "planning" ? "planning" : "cash_flow", start: answer.start ?? "",
          end: answer.end ?? "", source: answer.basis, trend: answer.rows, more: answer.partial, revision: "",
        }}/></Suspense>}
      </details>}
      <button type="button" className="button compact" onClick={() => void copy()}><Copy size={14}/> {t("aiCopy")}</button>
      <span className="sr-only" role="status">{copied && t(copied)}</span>
    </Panel>
  </article>;
}

export default function Intelligence({ org, user }: { org: string; user: string }) {
  const { t } = useTranslation();
  const query = useQueryClient();
  const scope = ["intelligence", org, user];
  const root = `/organizations/${org}/intelligence`;
  const storageKey = `finora.intelligence.${org}.${user}`;
  const [selected, select] = useState(() => sessionStorage.getItem(storageKey) ?? "");
  const [question, setQuestion] = useState("");
  const [currency, setCurrency] = useState<Currency>("USD");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [conversationLimit, setConversationLimit] = useState(() => selected ? 100 : page);
  const [messageLimit, setMessageLimit] = useState(page);
  const [older, setOlder] = useState<Message[]>([]);
  const [title, setTitle] = useState("");
  const [editor, setEditor] = useState<"rename" | "delete" | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const pending = useRef<AbortController | null>(null);
  const status = useQuery({ queryKey: [...scope, "status"], queryFn: () => identityApi<Availability>(root + "/status"),
    retry: false, refetchInterval: 30000 });
  const list = useQuery({ queryKey: [...scope, "list", conversationLimit],
    queryFn: () => identityApi<Conversation[]>(root + "/conversations?limit=" + conversationLimit), gcTime: 0 });
  const active = list.data?.find(item => item.id === selected);
  const messages = useQuery({
    queryKey: [...scope, "messages", selected], enabled: !!active, gcTime: 0,
    queryFn: () => identityApi<Message[]>(root + `/conversations/${selected}/messages?limit=${page}`),
  });
  const pick = (id: string) => {
    select(id); sessionStorage.setItem(storageKey, id);
    setMessageLimit(page); setOlder([]); setQuestion("");
  };
  const listRefresh = () => query.invalidateQueries({ queryKey: [...scope, "list"] });
  const action = useMutation({
    mutationFn: async (kind: "new" | "rename" | "delete") => {
      if (kind === "new") return identityApi<Conversation>(root + "/conversations", "POST", { title: t("aiNew") });
      return identityApi<Conversation | undefined>(root + "/conversations/" + selected,
        kind === "rename" ? "PATCH" : "DELETE", kind === "rename" ? { title: title.trim() } : undefined);
    },
    onSuccess: async (result, kind) => {
      if (kind === "new" && result) pick(result.id);
      if (kind === "delete") pick("");
      setEditor(null);
      await listRefresh();
      if (kind === "new") input.current?.focus();
    },
  });
  const send = useMutation({
    mutationFn: () => {
      pending.current = new AbortController();
      return identityApi<Message>(root + `/conversations/${selected}/messages`, "POST",
        { question: question.trim(), currency, start: start || null, end: end || null },
        undefined, pending.current.signal);
    },
    onSettled: () => { pending.current = null; },
    onSuccess: async () => {
      setQuestion(""); setOlder([]); setMessageLimit(page);
      await Promise.all([query.invalidateQueries({ queryKey: [...scope, "messages", selected] }), listRefresh()]);
      input.current?.focus();
    },
  });
  const loadOlder = useMutation({
    mutationFn: () => identityApi<Message[]>(root + `/conversations/${selected}/messages?limit=${page}&offset=${messageLimit}`),
    onSuccess: data => { setOlder([...older, ...data]); setMessageLimit(messageLimit + page); },
  });
  const submit = (event: FormEvent) => { event.preventDefault(); if (question.trim() && active && !send.isPending) send.mutate(); };
  const error = (send.error?.name === "AbortError" ? null : send.error) ?? action.error ?? loadOlder.error ?? messages.error ?? list.error;
  const loading = action.isPending || send.isPending || loadOlder.isPending;
  const more = messageLimit === page ? messages.data?.length === page : older.length === messageLimit - page;
  return <>
    <div className="page-heading"><div><h1>{t("aiTitle")}</h1><p>{t("aiSubtitle")}</p></div>
      <button className="button compact intelligence-availability" type="button" onClick={() => void status.refetch()} disabled={status.isFetching}>
        {t(status.isPending ? "aiChecking" : status.data?.available ? "aiLocal" :
          status.data?.enabled === false ? "aiDisabled" : "aiUnavailable")} · {t("aiRefresh")}
      </button>
    </div>
    <div className="intelligence-layout">
      <Panel className="intelligence-history">
        <h2>{t("aiHistory")}</h2>
        <button className="button compact" type="button" onClick={() => action.mutate("new")} disabled={loading}><Plus size={16}/> {t("aiNew")}</button>
        {list.isPending ? <p role="status">{t("accountLoading")}</p> : !list.data?.length && <p>{t("aiNoHistory")}</p>}
        <ul>{list.data?.map(item => <li key={item.id}><button className="button compact" type="button" aria-pressed={item.id === selected}
          onClick={() => pick(item.id)} disabled={loading}>{item.title}</button></li>)}</ul>
        {list.data?.length === conversationLimit && conversationLimit < 100 && <button className="button compact" type="button"
          onClick={() => setConversationLimit(conversationLimit + page)} disabled={loading}>{t("aiMore")}</button>}
      </Panel>
      <div className="intelligence-chat">
        {active ? <>
          <div className="intelligence-heading"><h2>{active.title}</h2>
            <button className="button compact" type="button" onClick={() => { setTitle(active.title); setEditor("rename"); }} disabled={loading}><Pencil size={14}/> {t("aiRename")}</button>
            <button className="button compact" type="button" onClick={() => setEditor("delete")} disabled={loading}><Trash2 size={14}/> {t("aiDelete")}</button>
          </div>
          {messages.isPending ? <div className="planning-skeleton" role="status"><span className="sr-only">{t("aiWorking")}</span><i/><i/><i/></div> :
            more && <button className="button compact" type="button" onClick={() => loadOlder.mutate()} disabled={loading}>{t("aiOlder")}</button>}
          {[...(messages.data ?? []), ...older].reverse().map(message => <ResponseCard key={message.id} message={message}/>)}
          <Panel>
            {messages.data?.length === 0 && <div className="intelligence-suggestions">{suggestions.map(key =>
              <button className="button compact" key={key} type="button" onClick={() => { setQuestion(t(key)); input.current?.focus(); }}>{t(key)}</button>)}</div>}
            <form className="intelligence-form" onSubmit={submit}>
              <label>{t("aiAsk")}<textarea ref={input} value={question} rows={3} maxLength={1000} required
                onChange={event => setQuestion(event.target.value)} disabled={send.isPending}/></label>
              <div className="intelligence-heading">
                <label>{t("currency")}<select value={currency} onChange={event => setCurrency(event.target.value as Currency)} disabled={send.isPending}>
                  {["USD", "BRL", "EUR"].map(unit => <option key={unit}>{unit}</option>)}
                </select></label>
                <details><summary>{t("aiRange")}</summary><div className="intelligence-heading">
                  <label>{t("fStart")}<input type="date" value={start} max={end || undefined} required={!!end}
                    onChange={event => setStart(event.target.value)} disabled={send.isPending}/></label>
                  <label>{t("fEnd")}<input type="date" value={end} min={start || undefined} required={!!start}
                    onChange={event => setEnd(event.target.value)} disabled={send.isPending}/></label>
                </div></details>
                <button className="button primary" type="submit" disabled={send.isPending || !question.trim()}><Send size={16}/> {t("aiSend")}</button>
                {send.isPending && <button className="button compact" type="button" onClick={() => pending.current?.abort()}>{t("cancel")}</button>}
              </div>
            </form>
            {send.isPending && <p role="status" aria-live="polite">{t("aiWorking")}</p>}
          </Panel>
        </> : <Empty title={t("aiNoHistory")}/>}
        {error && <p role="alert">{t(error instanceof ApiError && error.status === 429 ? "aiBusy" :
          error instanceof ApiError && error.status === 422 ? "aiInvalid" : "fFailed")}</p>}
        <p className="muted">{t("aiPrivacy")}</p>
      </div>
    </div>
    {editor && <Modal title={t(editor === "rename" ? "aiRename" : "aiDelete")} closeLabel={t("close")} onClose={() => setEditor(null)}>
      <form onSubmit={event => { event.preventDefault(); action.mutate(editor); }} className="intelligence-form">
        {editor === "rename" ? <label>{t("aiName")}<input value={title} onChange={event => setTitle(event.target.value)} maxLength={100} required/></label> :
          <p>{t("aiDeleteConfirm")}</p>}
        <button className="button primary" disabled={action.isPending}>{t(editor === "rename" ? "aiSaveName" : "aiDelete")}</button>
        {action.error && <p role="alert">{t("fFailed")}</p>}
      </form>
    </Modal>}
  </>;
}
