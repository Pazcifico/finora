import type { Currency } from "./financeData";

export const reportKinds = ["income_expense", "cash_flow", "accounts", "categories", "transactions", "transfers", "budgets", "goals", "planning"] as const;
export type ReportKind = typeof reportKinds[number];
export type ReportFilter = {
  kind: ReportKind; currency: Currency; start: string; end: string;
  account_id?: string | null; category_id?: string | null; direction?: string | null; status: string;
  compare: string; compare_start?: string | null; compare_end?: string | null;
  horizon: number; scenario_id?: string | null;
};
export type Report = {
  kind: ReportKind; currency: Currency; start: string; end: string; source: string; comparison: string[] | null;
  metrics: { key: string; value: string; previous: string | null; delta: string | null; percent: string | null }[];
  columns: { key: string; type: "text" | "money" | "date" | "percent" }[];
  rows: (string | null)[][]; trend: (string | null)[][]; more: boolean; revision: string;
};
export type SavedReport = { id: string; name: string; filters: ReportFilter; created_at: string };
export type ExportRecord = { id: string; kind: ReportKind; format: string; status: string; created_at: string; filters: ReportFilter };
export type ExportFormat = "pdf" | "xlsx" | "csv";
export const importFields = ["date", "description", "amount", "currency", "direction", "account_id", "category_id", "notes"] as const;
export type ImportField = typeof importFields[number];
export type CsvInput = { content: string; mapping: Partial<Record<ImportField, string>>; delimiter: "," | ";"; preview_token?: string };
export type ImportPreview = { valid: number; rejected: number; token: string | null; rows: {
  line: number; errors: string[]; currency: string; description: string | null; date: string | null; amount: string | null;
}[] };
export type ImportResult = { id: string; imported: number; rejected: number; replayed: boolean };
export const maxCsvBytes = 512 * 1024;

export function headerCells(content: string, delimiter: string) {
  const values: string[] = [];
  const text = content.replace(/^\uFEFF/, "");
  let quoted = false;
  let cell = "";
  for (let index = 0; index < text.length; index++) {
    const char = text[index];
    if (char === '"') {
      if (quoted && text[index + 1] === '"') { cell += '"'; index++; }
      else if (quoted || !cell) quoted = !quoted;
      else cell += char;
    } else if (!quoted && char === delimiter) {
      values.push(cell); cell = "";
    } else if (!quoted && (char === "\r" || char === "\n")) {
      break;
    } else cell += char;
  }
  values.push(cell);
  return values.length <= 32 && values.every(value => value && value.length <= 100) && new Set(values).size === values.length ? values : [];
}

export function periodRange(reference: string, period: "month" | "quarter" | "year") {
  const [year, month] = reference.split("-").map(Number);
  const size = period === "year" ? 12 : period === "quarter" ? 3 : 1;
  const offset = Math.floor((month - 1) / size) * size;
  return [new Date(Date.UTC(year, offset, 1)).toISOString().slice(0, 10),
    new Date(Date.UTC(year, offset + size, 0)).toISOString().slice(0, 10)] as const;
}

export function defaultReport(): ReportFilter {
  const now = new Date().toISOString().slice(0, 10);
  const [start] = periodRange(now, "month");
  return { kind: "income_expense", currency: "USD", start, end: now, compare: "none", status: "posted", horizon: 30 };
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
