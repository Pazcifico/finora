export const currencies = ["USD", "BRL", "EUR"] as const;
export type Currency = typeof currencies[number];
export const categories = ["sales", "services", "software", "operations", "marketing", "team"] as const;
export type Category = typeof categories[number];
export type Direction = "income" | "expense";
export type Transaction = {
  id: string;
  name: string;
  date: string;
  category: Category;
  direction: Direction;
  currency: Currency;
  cents: number;
};
export const periods = [30, 90, 180] as const;
export type Period = typeof periods[number];
export const budgetLimits = {
  USD: { software: 60_000, operations: 330_000, marketing: 280_000, team: 500_000 },
  BRL: { software: 120_000, operations: 660_000, marketing: 560_000, team: 1_000_000 },
  EUR: { software: 48_000, operations: 264_000, marketing: 224_000, team: 400_000 },
};
export const budgetCategories = ["software", "operations", "marketing", "team"] as const;

function daysAgo(days: number) {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() - days);
  return date.toISOString().slice(0, 10);
}

export const today = () => daysAgo(0);

const entries = [
  ["Atlas Studio", "sales", "income", 825000, 1],
  ["Linear Labs", "software", "expense", 12400, 2],
  ["Northstar Collective", "services", "income", 460000, 4],
  ["Forma Workspace", "operations", "expense", 185000, 5],
  ["Studio Meridian", "marketing", "expense", 142500, 7],
  ["Pioneer & Co.", "sales", "income", 685000, 9],
  ["Fieldwork Partners", "team", "expense", 318000, 12],
  ["Summit Digital", "services", "income", 525000, 14],
  ["Pilot Software", "software", "expense", 42800, 17],
  ["Harbor Creative", "marketing", "expense", 88200, 19],
  ["Orbit Design", "sales", "income", 420000, 22],
  ["Rivet Operations", "operations", "expense", 97500, 26],
] as const;

const seed: Transaction[] = currencies.flatMap((currency, currencyIndex) =>
  Array.from({ length: 12 }, (_, month) => entries.map(([name, category, direction, cents, age], index) => ({
    id: [currency, month, index].join("-"),
    name, category, direction, currency,
    date: daysAgo(age + month * 30),
    cents: Math.round(cents * [1, 2, 0.8][currencyIndex] * (1 - (month % 5) * 0.08)),
  }))).flat(),
);

export function readStorage(key: string) {
  try { return localStorage.getItem(key); } catch { return null; }
}

export function writeStorage(key: string, value: string) {
  try { localStorage.setItem(key, value); } catch { /* The current session remains usable. */ }
}

export function isDate(value: string) {
  const parsed = new Date(value);
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(+parsed)
    && parsed.toISOString().slice(0, 10) === value;
}

function isTransaction(value: unknown): value is Transaction {
  if (!value || typeof value !== "object") return false;
  const row = value as Partial<Transaction>;
  return typeof row.id === "string" && typeof row.name === "string" && typeof row.date === "string"
    && isDate(row.date) && currencies.some(currency => currency === row.currency)
    && categories.some(category => category === row.category)
    && (row.direction === "income" || row.direction === "expense")
    && typeof row.cents === "number" && Number.isSafeInteger(row.cents)
    && row.cents > 0 && row.cents <= 99_999_999_999;
}

export const demoRowLimit = 50000;

export function originalTransactions(): Transaction[] {
  return seed.map(row => ({ ...row }));
}

export function loadTransactions(key = "finora.transactions.v1"): Transaction[] {
  try {
    const value: unknown = JSON.parse(readStorage(key) ?? "null");
    if (Array.isArray(value) && value.every(isTransaction)) return value;
  } catch { /* Fall back to the fictitious dataset. */ }
  return originalTransactions();
}

export function inPeriod(row: Transaction, days: Period, offset = 0) {
  return row.date >= daysAgo(days + offset - 1) && row.date <= daysAgo(offset);
}

export function summarize(rows: Transaction[]) {
  const income = rows.reduce((sum, row) => sum + (row.direction === "income" ? row.cents : 0), 0);
  const expense = rows.reduce((sum, row) => sum + (row.direction === "expense" ? row.cents : 0), 0);
  if (!Number.isSafeInteger(income) || !Number.isSafeInteger(expense)) {
    throw new RangeError("Demo totals exceed the exact cent range");
  }
  return { income, expense, net: income - expense };
}

export function flow(rows: Transaction[], days: Period) {
  return Array.from({ length: 6 }, (_, index) => {
    const offset = (5 - index) * (days / 6);
    const start = daysAgo(offset + days / 6 - 1);
    const end = daysAgo(offset);
    return { date: start, end, ...summarize(rows.filter(row => row.date >= start && row.date <= end)) };
  });
}

export function money(cents: number, currency: Currency, locale: string, signDisplay: "auto" | "exceptZero" = "auto") {
  return new Intl.NumberFormat(locale, { style: "currency", currency, signDisplay }).format(cents / 100);
}

export function displayDate(date: string, locale: string) {
  return new Intl.DateTimeFormat(locale, { month: "short", day: "numeric", timeZone: "UTC" }).format(new Date(date));
}

export function displayDateRange(start: string, end: string, locale: string) {
  return `${displayDate(start, locale)} – ${displayDate(end, locale)}`;
}

export const moneyInput = (cents: number, locale: string) =>
  new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: false }).format(cents / 100);

export function parseCents(value: string, locale: string) {
  const separator = locale === "pt-BR" ? "," : ".";
  const parts = value.trim().split(separator);
  if (parts.length > 2 || !/^\d{1,9}$/.test(parts[0]) || (parts.length === 2 && !/^\d{1,2}$/.test(parts[1]))) return 0;
  return Number(parts[0]) * 100 + Number((parts[1] ?? "").padEnd(2, "0"));
}
