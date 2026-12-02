import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { displayDate, displayDateRange } from "./demo";
import { chartScale, formatAmount, formatPercent, minorUnits, type Dashboard } from "./financeData";
import { Empty, Panel } from "./ui";

export default function FinanceDashboard({ data }: { data: Dashboard }) {
  const { t, i18n } = useTranslation();
  const locale = i18n.language;
  const money = (amount: string) => formatAmount(amount, data.currency, locale);
  const flowAxis = chartScale(data.flow.flatMap(row => [row.income, row.expense]));
  const spendingAxis = chartScale(data.categories.map(row => row.amount));
  const chart = data.flow.map(row => ({
    ...row, incomeAxis: flowAxis(row.income), expenseAxis: flowAxis(row.expense),
  }));
  const spending = data.categories.map(row => ({ ...row, axis: spendingAxis(row.amount) }));
  const tooltipStyle = { background: "var(--surface)", borderColor: "var(--border)" };
  return <>
    <div className="metrics">{([
      ["balance", data.balance, null], ["income", data.totals.income, data.previous.income],
      ["expense", data.totals.expense, data.previous.expense], ["fCashResult", data.totals.net, data.previous.net],
    ] as const).map(([label, value, previous]) => {
      const baseline = previous ? minorUnits(previous) : 0n;
      const size = baseline < 0n ? -baseline : baseline;
      const change = size ? (minorUnits(value) - baseline) * 10_000n / size : null;
      return <Panel key={label} className={`metric ${label === "balance" ? "balance" : ""}`}>
        <h2>{t(label)}</h2><div className="metric-value">{money(value)}</div>
        {previous !== null && <p className="metric-note">{change === null ? t("noPrior") :
          `${formatPercent(change, locale, true)} ${t("vsPrior")}`}</p>}
      </Panel>;
    })}</div>
    <div className="overview-grid">
      <Panel><div className="panel-heading flow-heading"><div><h2>{t("cashFlow")}</h2><p>{t("cashSubtitle")}</p></div>
        <div className="legend"><span className="legend-dot" style={{ background: "var(--chart-a)" }}/>{t("income")}
          <span className="legend-dot" style={{ background: "var(--chart-c)" }}/>{t("expense")}</div></div>
        {data.flow.some(bucket => minorUnits(bucket.income) || minorUnits(bucket.expense)) ?
          <div className="flow-chart"><ResponsiveContainer width="100%" height="100%">
            <BarChart data={chart} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={4}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="4 4" vertical={false}/>
              <XAxis dataKey="date" tickFormatter={(date: string) => displayDate(date, locale)} minTickGap={12}
                axisLine={false} tickLine={false} tick={{ fill: "var(--muted)", fontSize: 12 }}/>
              <YAxis hide/>
              <Tooltip contentStyle={tooltipStyle} itemStyle={{ color: "var(--text)" }}
                labelFormatter={date => {
                  const bucket = chart.find(row => row.date === String(date));
                  return bucket ? displayDateRange(bucket.date, bucket.end, locale) : "";
                }}
                formatter={(_value, name, item) => {
                  const income = name === "incomeAxis";
                  const bucket = chart.find(row => row.date === (item.payload as { date?: string }).date);
                  return [money((income ? bucket?.income : bucket?.expense) ?? "0.00"), t(income ? "income" : "expense")];
                }}/>
              <Bar dataKey="incomeAxis" fill="var(--chart-a)" radius={[4, 4, 0, 0]} maxBarSize={30} isAnimationActive={false}/>
              <Bar dataKey="expenseAxis" fill="var(--chart-c)" radius={[4, 4, 0, 0]} maxBarSize={30} isAnimationActive={false}/>
            </BarChart></ResponsiveContainer></div> : <Empty title={t("noFlow")}/>}
      </Panel>
      <Panel><div className="panel-heading"><h2>{t("spending")}</h2></div>
        {data.categories.length ? <><div className="donut"><ResponsiveContainer width="100%" height="100%">
          <PieChart><Pie data={spending} dataKey="axis" nameKey="name" innerRadius="65%" outerRadius="96%" stroke="none" isAnimationActive={false}>
            {spending.map(row => <Cell key={row.id} fill={row.color}/>)}
          </Pie><Tooltip contentStyle={tooltipStyle} itemStyle={{ color: "var(--text)" }}
            formatter={(_value, name, item) => [money((item.payload as { amount: string }).amount), String(name)]}/>
          </PieChart>
        </ResponsiveContainer></div><ul className="category-list">{data.categories.map(row =>
          <li key={row.id}><span className="legend-dot" style={{ background: row.color }}/><span>{row.name}</span><strong>{money(row.amount)}</strong></li>)}</ul></>
          : <Empty title={t("noExpenses")}/>}</Panel>
      <Panel><div className="panel-heading"><h2>{t("recent")}</h2></div>
        {data.recent.length ? <ul className="finance-list">{data.recent.map(row =>
          <li key={row.id}><span>{row.description}<small>{displayDate(row.date, locale)}</small></span><strong>{money(row.direction === "expense" ? "-" + row.amount : row.amount)}</strong></li>)}</ul>
          : <Empty title={t("fNone")}/>}</Panel>
      <Panel><div className="panel-heading"><h2>{t("fDistribution")}</h2></div>
        {data.accounts.length ? <ul className="finance-list">{data.accounts.map(row =>
          <li key={row.id}>{row.name}<strong>{money(row.balance)}</strong></li>)}</ul> : <Empty title={t("fNone")}/>}</Panel>
    </div>
  </>;
}
