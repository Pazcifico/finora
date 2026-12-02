import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowDownLeft, ArrowUpRight, CalendarDays, ChartNoAxesCombined, CircleAlert, Plus, TriangleAlert, Wallet } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { budgetCategories, budgetLimits, displayDate, displayDateRange, flow, inPeriod, money, periods, summarize, type Currency, type Period, type Transaction } from "./demo";
import { Empty, Panel } from "./ui";
import { TransactionTable } from "./Transactions";

const chartColors = ["var(--chart-a)", "var(--chart-b)", "var(--chart-c)", "var(--chart-d)"];
const tooltipStyle = { background: "var(--surface)", color: "var(--text)", border: "1px solid var(--border)", borderRadius: 10, boxShadow: "var(--shadow)" };
const tooltipText = { color: "var(--text)" };
const compact = (cents: number, currency: Currency, locale: string) =>
  cents > 0 && cents < 100 ? money(cents, currency, locale) :
    new Intl.NumberFormat(locale, { style: "currency", currency, notation: "compact", maximumFractionDigits: 1 }).format(cents / 100);

export default function Overview({ rows, currency, locale, onCreate }: {
  rows: Transaction[]; currency: Currency; locale: string; onCreate: () => void;
}) {
  const { t } = useTranslation();
  const [days, setDays] = useState<Period>(30);
  const current = rows.filter(row => inPeriod(row, days));
  const buckets = flow(current, days);
  const totals = summarize(current);
  const previous = summarize(rows.filter(row => inPeriod(row, days, days)));
  const stats = [
    { label: "balance", value: summarize(rows).net, before: summarize(rows.filter(row => row.date < buckets[0].date)).net, icon: Wallet },
    { label: "income", value: totals.income, before: previous.income, icon: ArrowDownLeft },
    { label: "expense", value: totals.expense, before: previous.expense, icon: ArrowUpRight },
    { label: "net", value: totals.net, before: previous.net, icon: ChartNoAxesCombined },
  ] as const;
  const spending = budgetCategories.map((category, index) => ({
    category, name: t(category), value: summarize(current.filter(row => row.category === category)).expense,
    color: chartColors[index],
  }));
  const percent = (value: number, signDisplay: "auto" | "exceptZero" = "auto") =>
    new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 1, signDisplay }).format(value);
  return <>
    <div className="page-heading overview-heading">
      <div><h1>{t("overview")}</h1><p>{t("overviewIntro")}</p></div>
      <div className="page-actions"><label className="period"><CalendarDays size={16}/><select aria-label={t("period")} value={days} onChange={event => setDays(Number(event.target.value) as Period)}>
        {periods.map(value => <option key={value} value={value}>{t("days", { count: value })}</option>)}
      </select></label><button className="button primary" onClick={onCreate}><Plus size={18}/>{t("newEntry")}</button></div>
    </div>
    <div className="metrics">{stats.map(({ label, value, icon: Icon, ...baseline }) => {
      const before = baseline.before;
      const change = before ? (value - before) / Math.abs(before) : null;
      return <Panel key={label} className={`metric ${label === "balance" ? "balance" : ""}`}>
        <div className={`metric-label ${label}`}><h2>{t(label)}</h2><span><Icon size={17} strokeWidth={2} aria-hidden="true"/></span></div>
        <div className="metric-value" data-testid={label}>{money(value, currency, locale)}</div>
        <div className="metric-note">{change === null ? t("noPrior") :
          <><b className={(label === "expense" ? change <= 0 : change >= 0) ? "positive" : "negative"}>{percent(change, "exceptZero")}</b> {t("vsPrior")}</>}</div>
      </Panel>;
    })}</div>
    <div className="overview-grid">
      <Panel>
        <div className="panel-heading flow-heading"><div><h2>{t("cashFlow")}</h2><p>{t("cashSubtitle")}</p></div>
          <div className="legend"><span className="legend-dot" style={{ background: "var(--chart-a)" }}/>{t("income")}
            <span className="legend-dot" style={{ background: "var(--chart-c)" }}/>{t("expense")}</div></div>
        {current.length ? <div className="flow-chart" data-testid="flow-chart"><ResponsiveContainer width="100%" height="100%">
          <BarChart data={buckets} margin={{ top: 8, right: 12, bottom: 0, left: 0 }} barGap={4}>
            <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="4 4"/>
            <XAxis dataKey="date" tickFormatter={date => displayDate(String(date), locale)} minTickGap={15} axisLine={false} tickLine={false} tick={{fill: "var(--muted)", fontSize: 12}}/>
            <YAxis width={62} allowDecimals={false} tickFormatter={value => compact(Number(value), currency, locale)} axisLine={false} tickLine={false} tick={{fill: "var(--muted)", fontSize: 12}}/>
            <Tooltip contentStyle={tooltipStyle} itemStyle={tooltipText} cursor={{ fill: "var(--surface-soft)" }} isAnimationActive={false}
              labelFormatter={value => {
                const bucket = buckets.find(item => item.date === value);
                return bucket ? displayDateRange(bucket.date, bucket.end, locale) : "";
              }}
              formatter={(value, name) => [money(Number(value), currency, locale), t(String(name))]}/>
            <Bar dataKey="income" fill="var(--chart-a)" radius={[4, 4, 0, 0]} maxBarSize={30} isAnimationActive={false}/>
            <Bar dataKey="expense" fill="var(--chart-c)" radius={[4, 4, 0, 0]} maxBarSize={30} isAnimationActive={false}/>
          </BarChart>
        </ResponsiveContainer></div> : <Empty title={t("noFlow")}/>}
      </Panel>
      <Panel>
        <div className="panel-heading"><h2>{t("spending")}</h2><p>{t("spendingSubtitle")}</p></div>
        {totals.expense ? <>
          <div className="donut"><ResponsiveContainer width="100%" height="100%">
            <PieChart><Pie data={spending.filter(item => item.value)} dataKey="value" nameKey="name" innerRadius="71%" outerRadius="96%" paddingAngle={3} stroke="none" isAnimationActive={false}>
              {spending.filter(item => item.value).map(item => <Cell key={item.category} fill={item.color}/>)}
            </Pie><Tooltip contentStyle={tooltipStyle} itemStyle={tooltipText} isAnimationActive={false} formatter={value => money(Number(value), currency, locale)}/></PieChart>
          </ResponsiveContainer><div className="donut-total"><small>{t("totalExpenses")}</small><strong>{money(totals.expense, currency, locale)}</strong></div></div>
          <ul className="category-list">{spending.map(item => <li key={item.category}><span style={{ background: item.color }} className="legend-dot"/><span>{item.name}</span><strong>{money(item.value, currency, locale)}</strong></li>)}</ul>
        </> : <Empty title={t("noExpenses")}/>}
      </Panel>
      <Panel>
        <div className="panel-heading split"><h2>{t("recent")}</h2><Link className="button compact" to="/transactions">{t("viewAll")}</Link></div>
        <TransactionTable rows={[...current].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 5)} locale={locale}/>
      </Panel>
      <div className="insights">
        <Panel><div className="panel-heading"><h2>{t("performance")}</h2><p>{t("performanceNote")}</p></div>
          <div className="margin"><span>{t("margin")}</span><strong>{totals.income ? percent(totals.net / totals.income) : "—"}</strong></div>
        </Panel>
        <Panel><div className="panel-heading"><h2>{t("budgetUsage")}</h2><p>{t("budgetNote")}</p></div>
          <ul className="budget-list">{spending.map(item => {
            const limit = budgetLimits[currency][item.category] * (days / 30);
            const ratio = item.value / limit;
            const state = item.value > limit ? "budgetOver" : item.value === limit ? "budgetReached" : item.value * 5 >= limit * 4 ? "budgetNear" : "budgetOnTrack";
            const AlertIcon = state === "budgetOver" ? CircleAlert : TriangleAlert;
            const percentage = percent(ratio);
            const usage = t("budgetSpent", { spent: money(item.value, currency, locale), limit: money(limit, currency, locale) });
            return <li key={item.category} className={state}>
              <div className="budget-label"><span>{item.name}</span><strong>{percentage}</strong></div>
              <meter min={0} max={limit} value={Math.min(item.value, limit)} aria-label={item.name} aria-valuetext={`${percentage} · ${usage} · ${t(state)}`}/>
              <div className="budget-detail"><span>{usage}</span><span role="status" className="budget-alert">
                {state !== "budgetOnTrack" && <><AlertIcon size={13} aria-hidden="true"/>{t(state)}</>}
              </span></div>
            </li>;
          })}</ul>
        </Panel>
      </div>
    </div>
  </>;
}
