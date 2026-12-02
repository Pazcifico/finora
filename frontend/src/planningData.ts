import type { Currency } from "./financeData";

export type Plan = { id: string; name: string; description: string; currency: Currency };
export type Budget = Plan & {
  category_id: string; amount: string; period: string; start_date: string; end_date: string; archived: boolean;
  spent: string; remaining: string; excess: string; utilization: string; state: "within" | "near" | "reached" | "over";
};
export type BudgetSummary = { currency: Currency; planned: string; spent: string; remaining: string; excess: string; budgets: Budget[] };
export type Goal = Plan & { amount: string; saved: string; due_date: string; priority: string; status: string };
export type Contribution = { id: string; amount: string; date: string; note: string };
export type Adjustment = { id?: string; label: string; kind: string; amount: string; event_date: string };
export type Scenario = Plan & { income_bps: number; expense_bps: number; archived: boolean; adjustments: Adjustment[] };
export type Movement = Plan & { date: string; amount: string; direction: string; archived: boolean };
export type Alert = { id: string; kind: string; currency: Currency; label: string; created_at: string; read_at: string | null };
export type AlertRule = { id: string; kind: string; currency: Currency; threshold: string; active: boolean };
export type Projection = {
  currency: Currency; opening: string; history_income: string; history_expense: string;
  points: { date: string; known: string; estimate: string; base: string; scenario: string | null }[];
};
export type CalendarEvent = { date: string; label: string; direction: string; amount: string; source: "actual" | "planned" | "recurring" | "goal" };
export type Calendar = { items: CalendarEvent[]; more: boolean; currency: Currency };
export const budgetState = { within: "pWithin", near: "pNear", reached: "pReached", over: "pOver" } as const;
export const unitOptions: Currency[] = ["USD", "BRL", "EUR"];
export const alertKinds = ["budget_near", "budget_reached", "budget_over", "goal_due", "goal_complete", "low_balance"];
export const todayDate = () => new Date().toISOString().slice(0, 10);
export const tomorrowDate = () => new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);
export const planningPages = {
  budgets: "pBudgets", goals: "pGoals", planning: "pPlanning", calendar: "pCalendar",
  scenarios: "pScenarios", alerts: "pAlerts",
} as const;
export type PlanningPage = keyof typeof planningPages;
