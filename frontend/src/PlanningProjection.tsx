import { useTranslation } from "react-i18next";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { displayDate } from "./demo";
import { chartScale, formatAmount, formatMinorUnits, minorUnits } from "./financeData";
import type { Projection } from "./planningData";
import { Panel } from "./ui";

export default function PlanningProjection({ data }: { data: Projection }) {
  const { t, i18n } = useTranslation();
  const money = (value: string) => formatAmount(value, data.currency, i18n.language);
  const closing = data.points[data.points.length - 1];
  if (!closing) return null;
  const scale = chartScale(data.points.flatMap(item => item.scenario === null ? [item.base] : [item.base, item.scenario]));
  const points = data.points.map(item => ({ ...item, baseAxis: scale(item.base),
    hypotheticalAxis: item.scenario === null ? null : scale(item.scenario) }));
  return <>
    <div className="metrics planning-metrics">
      {([
        ["pOpening", data.opening], ["pKnown", closing.known], ["pEstimate", closing.estimate],
        ["pForecast", closing.base],
      ] as const).map(([key, value]) => <Panel key={key} className="metric">
        <h2>{t(key)}</h2><strong className="metric-value">{money(value)}</strong>
      </Panel>)}
    </div>
    <Panel><div className="panel-heading flow-heading"><div>
      <h2>{t(closing.scenario === null ? "pBase" : "pComparison")}</h2><p>{t("pForecastNote")}</p></div>
      <div className="legend"><span className="legend-dot" style={{background: "var(--chart-a)"}}/>{t("pBase")}
        {closing.scenario !== null && <><span className="legend-dot" style={{background: "var(--chart-c)"}}/>{t("pAlternative")}</>}</div>
    </div>
      <div className="flow-chart"><ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 9, right: 16, bottom: 0, left: 12 }}>
          <CartesianGrid stroke="var(--border)" vertical={false}/>
          <XAxis dataKey="date" minTickGap={26} tick={{fill:"var(--muted)",fontSize:12}}
            tickFormatter={day => displayDate(String(day), i18n.language)}/>
          <YAxis hide domain={["auto","auto"]}/>
          <Tooltip contentStyle={{background:"var(--surface)", borderColor:"var(--border)"}} itemStyle={{color:"var(--text)"}}
            labelFormatter={day => displayDate(String(day), i18n.language)}
            formatter={(_value, name, item) => {
              const record = item.payload as Projection["points"][number];
              return [money((name === "baseAxis" ? record.base : record.scenario) ?? "0"), t(name === "baseAxis" ? "pBase" : "pAlternative")];
            }}/>
          <Line dataKey="baseAxis" dot={false} strokeWidth={2} stroke="var(--chart-a)" isAnimationActive={false}/>
          {closing.scenario !== null && <Line dataKey="hypotheticalAxis" dot={false} strokeWidth={2}
            stroke="var(--chart-c)" strokeDasharray="5 3" isAnimationActive={false}/>}
        </LineChart>
      </ResponsiveContainer></div>
      <ul className="finance-list">
        <li>{t("pHistoricalIncome")}<strong>{money(data.history_income)}</strong></li>
        <li>{t("pHistoricalExpense")}<strong>{money(data.history_expense)}</strong></li>
        {closing.scenario !== null && <>
          <li>{t("pAlternative")}<strong>{money(closing.scenario)}</strong></li>
          <li>{t("pImpact")}<strong>{formatMinorUnits(minorUnits(closing.scenario) - minorUnits(closing.base), data.currency, i18n.language)}</strong></li>
        </>}
      </ul>
    </Panel>
  </>;
}
