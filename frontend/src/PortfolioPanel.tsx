import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { budgetCategories, budgetLimits, categories, displayDate, inPeriod, summarize, today, type Currency, type Transaction } from "./demo";
import { formatMinorUnits } from "./financeData";
import { Empty, Panel } from "./ui";

const labels = {
  accounts: "fAccounts", categories: "fCategories", transfers: "fTransfers", budgets: "budgets",
  goals: "pGoals", alerts: "pAlerts", planning: "pPlanning", scenarios: "pScenarios",
  calendar: "pCalendar", reports: "reports", assistant: "aiTitle",
} as const;
export type PortfolioPage = keyof typeof labels;

export function PortfolioPanel({ page, rows, currency, locale }: {
  page: PortfolioPage; rows: Transaction[]; currency: Currency; locale: string;
}) {
  const { t } = useTranslation();
  const [scenario, setScenario] = useState(100);
  const [question, setQuestion] = useState("Cash");
  const [answer, setAnswer] = useState("");
  const windowRows = rows.filter(row => inPeriod(row, 30));
  const { income, expense, net } = summarize(windowRows);
  const balance = BigInt(summarize(rows).net);
  const reserve = ({ USD: 125000n, BRL: 250000n, EUR: 100000n })[currency];
  const amount = (cents: number | bigint) => formatMinorUnits(BigInt(cents), currency, locale);
  const forecast = (factor: number) => balance + BigInt(income) * BigInt(factor) / 100n - BigInt(expense);
  const categorySpend = (category: string) => windowRows.filter(row => row.category === category && row.direction === "expense")
    .reduce((total, row) => total + row.cents, 0);
  const budgets = budgetCategories.map(category => {
    const limit = budgetLimits[currency][category];
    const spent = categorySpend(category);
    const status = spent > limit ? "budgetOver" : spent === limit ? "budgetReached" : spent >= limit * 0.8 ? "budgetNear" : "budgetOnTrack";
    return { category, limit, spent, status };
  });
  const alerts = budgets.filter(row => row.status !== "budgetOnTrack");
  const content: Record<PortfolioPage, ReactNode> = {
    accounts: <PortfolioTable headers={[t("fAccount"), t("balance")]} rows={[
      [t("portfolioOperating"), amount(balance - reserve)], [t("portfolioReserve"), amount(reserve)],
    ]}/>,
    categories: <PortfolioTable headers={[t("category"), t("income"), t("expense")]} rows={categories.map(category => {
      const total = summarize(windowRows.filter(row => row.category === category));
      return [t(category), amount(total.income), amount(total.expense)];
    })}/>,
    transfers: <PortfolioTable headers={[t("description"), t("fSource"), t("fDestination"), t("amount")]} rows={[
      [t("portfolioReserveMove"), t("portfolioOperating"), t("portfolioReserve"), amount(reserve)],
    ]}/>,
    budgets: <PortfolioTable headers={[t("category"), t("pSpent"), t("pLimit"), t("rStatus")]} rows={budgets.map(row =>
      [t(row.category), amount(row.spent), amount(row.limit), t(row.status)])}/>,
    goals: <PortfolioTable headers={[t("pGoal"), t("pSaved"), t("pTarget")]} rows={[
      [t("portfolioGoal"), amount(reserve), amount(reserve * 3n)],
    ]}/>,
    alerts: alerts.length ? <PortfolioTable headers={[t("category"), t("rStatus")]} rows={alerts.map(row =>
      [t(row.category), t(row.status)])}/> : <Empty title={t("rEmpty")}/>,
    planning: <PortfolioTable headers={[t("pOpening"), t("income"), t("expense"), t("portfolioForecast")]} rows={[
      [amount(balance), amount(income), amount(expense), amount(forecast(100))],
    ]}/>,
    scenarios: <>
      <label className="portfolio-select">{t("portfolioAssumption")}<select value={scenario} onChange={event => setScenario(Number(event.target.value))}>
        {[80, 100, 120].map(value => <option value={value} key={value}>{value}%</option>)}
      </select></label>
      <PortfolioTable headers={[t("portfolioBaseline"), t("portfolioSelected"), t("pImpact")]} rows={[
        [amount(forecast(100)), amount(forecast(scenario)), amount(forecast(scenario) - forecast(100))],
      ]}/>
    </>,
    calendar: <PortfolioTable headers={[t("date"), t("description"), t("amount")]} rows={[
      [displayDate(today(), locale), t("portfolioReserveMove"), amount(reserve)],
      ...[...windowRows].sort((a, b) => b.date.localeCompare(a.date)).map(row =>
        [displayDate(row.date, locale), row.name, amount(row.direction === "expense" ? -row.cents : row.cents)]),
    ]}/>,
    reports: <>
      <PortfolioTable headers={[t("income"), t("expense"), t("fCashResult")]} rows={[[amount(income), amount(expense), amount(net)]]}/>
      <p>{t("portfolioRestricted")}</p>
    </>,
    assistant: <>
      <p>{t("portfolioAiNote")}</p>
      <label className="portfolio-select">{t("portfolioAssistant")}<select value={question} onChange={event => setQuestion(event.target.value)}>
        {["Cash", "Budget", "Forecast"].map(value => <option value={value} key={value}>{t("portfolioAi" + value)}</option>)}
      </select></label>
      <button className="button primary" onClick={() => setAnswer(question)}>{t("portfolioShow")}</button>
      <p role="status">{answer === "Cash" ? t("portfolioAiCashAnswer", { value: amount(net) }) :
        answer === "Budget" ? t("portfolioAiBudgetAnswer", { list: alerts.map(row => t(row.category)).join(", ") || t("rEmpty") }) :
          answer === "Forecast" ? t("portfolioAiForecastAnswer", { value: amount(forecast(100)) }) : ""}</p>
    </>,
  };
  return <>
    <div className="page-heading"><div><h1>{t(labels[page])}</h1><p>{t(
      page === "accounts" || page === "transfers" || page === "goals" ? "portfolioAllTime" : "portfolioWindow", { currency },
    )}</p></div></div>
    <Panel className="portfolio-panel">
      {(page === "planning" || page === "scenarios") && <p>{t("portfolioForecastNote")}</p>}
      {content[page]}
    </Panel>
  </>;
}

function PortfolioTable({ headers, rows }: { headers: string[]; rows: string[][] }) {
  return <div className="report-table"><table><thead><tr>
    {headers.map(header => <th key={header} scope="col">{header}</th>)}
  </tr></thead><tbody>
    {rows.map((row, index) => <tr key={index}>{row.map((value, column) => <td key={column}>{value}</td>)}</tr>)}
  </tbody></table></div>;
}
