import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useTranslation } from "react-i18next";
import { chartScale, formatAmount } from "./financeData";
import { displayDate } from "./demo";
import type { Report } from "./reportData";
import { Panel } from "./ui";

export default function ReportChart({ report }: { report: Report }) {
  const { t, i18n } = useTranslation();
  const projected = report.kind === "planning";
  const alternate = report.source === "hypothetical";
  const keys = projected ? ["pBase", "pAlternative"] : ["income", "expense"];
  const values = report.trend.map(row => ({
    date: row[0] ?? "", left: row[projected ? 3 : 1] ?? "0",
    right: row[projected ? 4 : 2] ?? "0",
  }));
  const scale = chartScale(values.flatMap(row => projected && !alternate ? [row.left] : [row.left, row.right]));
  const data = values.map(row => ({ ...row, leftAxis: scale(row.left), rightAxis: scale(row.right) }));
  const tooltip = <Tooltip contentStyle={{ background: "var(--surface)", borderColor: "var(--border)" }}
    itemStyle={{ color: "var(--text)" }} labelFormatter={value => displayDate(String(value), i18n.language)}
    formatter={(_value, name, item) => {
      const primary = name === "leftAxis";
      const row = item.payload as { left: string; right: string };
      return [formatAmount(primary ? row.left : row.right, report.currency, i18n.language), t(keys[primary ? 0 : 1])];
    }}/>;
  const axes = <>
    <CartesianGrid stroke="var(--border)" strokeDasharray="4 4" vertical={false}/>
    <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: "var(--muted)", fontSize: 12 }}
      minTickGap={20} tickFormatter={value => displayDate(String(value), i18n.language)}/>
    <YAxis hide domain={projected ? ["auto", "auto"] : [0, "auto"]}/>
    {tooltip}
  </>;
  return <Panel>
    <div className="panel-heading flow-heading">
      <h2>{t(projected ? "pForecast" : "cashFlow")}</h2>
      <div className="legend"><span className="legend-dot" style={{ background: "var(--chart-a)" }}/>{t(keys[0])}
        {(!projected || alternate) && <><span className="legend-dot" style={{ background: "var(--chart-c)" }}/>{t(keys[1])}</>}</div>
    </div>
    <div className="flow-chart"><ResponsiveContainer width="100%" height="100%">
      {projected ? <LineChart data={data}>{axes}
        <Line dataKey="leftAxis" dot={false} stroke="var(--chart-a)" isAnimationActive={false}/>
        {alternate && <Line dataKey="rightAxis" dot={false} stroke="var(--chart-c)" strokeDasharray="5 3" isAnimationActive={false}/>}
      </LineChart> : <BarChart data={data}>{axes}
        <Bar dataKey="leftAxis" fill="var(--chart-a)" maxBarSize={26} isAnimationActive={false}/>
        <Bar dataKey="rightAxis" fill="var(--chart-c)" maxBarSize={26} isAnimationActive={false}/>
      </BarChart>}
    </ResponsiveContainer></div>
  </Panel>;
}
