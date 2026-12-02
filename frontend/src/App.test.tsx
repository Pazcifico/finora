import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { flow, inPeriod, money, parseCents, summarize, today, type Transaction } from "./demo";
import i18n from "./i18n";

vi.mock("recharts", () => {
  const chart = () => null;
  return {
    Bar: chart, BarChart: chart, CartesianGrid: chart, Cell: chart, Pie: chart,
    PieChart: chart, ResponsiveContainer: chart, Tooltip: chart, XAxis: chart, YAxis: chart,
  };
});

const health = vi.fn();
function open(path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<I18nextProvider i18n={i18n}><QueryClientProvider client={client}>
    <MemoryRouter initialEntries={[path]}><App/></MemoryRouter>
  </QueryClientProvider></I18nextProvider>);
}

beforeEach(async () => {
  localStorage.clear();
  await i18n.changeLanguage("en-US");
  health.mockReset().mockResolvedValue({ ok: true, json: async () => ({ status: "healthy" }) });
  vi.stubGlobal("fetch", health);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("Finora demo workspace", () => {
  it("loads health and navigates through the workspace and fallback", async () => {
    const app = open();
    await screen.findByRole("heading", { name: "Overview" }, { timeout: 4000 });
    expect(await screen.findByText("Backend connected")).toBeInTheDocument();
    expect(health).toHaveBeenCalledWith(expect.stringMatching(/\/api\/v1\/health$/), expect.objectContaining({ signal: expect.any(AbortSignal) }));
    for (const name of ["Transactions", "Budgets", "Reports", "Finora Intelligence", "Settings"]) {
      fireEvent.click(within(screen.getByRole("navigation", { name: "Navigation" })).getByRole("link", { name }));
      expect(screen.getByRole("heading", { level: 1, name })).toBeInTheDocument();
    }
    app.unmount();
    open("/unknown");
    expect(screen.getByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
  });

  it("shows an API error and retries", async () => {
    health.mockResolvedValueOnce({ ok: false });
    open("/reports");
    fireEvent.click(await screen.findByRole("button", { name: /Backend unavailable/ }));
    expect(await screen.findByText("Backend connected")).toBeInTheDocument();
  });

  it("switches and persists theme, language and currency", async () => {
    open("/transactions");
    fireEvent.click(screen.getByRole("button", { name: "Theme" }));
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
    fireEvent.change(screen.getByRole("combobox", { name: "Language" }), { target: { value: "pt-BR" } });
    expect(await screen.findByRole("heading", { name: "Transações" })).toBeInTheDocument();
    fireEvent.change(screen.getByRole("combobox", { name: "Moeda" }), { target: { value: "BRL" } });
    expect(localStorage.getItem("finora.theme")).toBe("dark");
    expect(localStorage.getItem("finora.language")).toBe("pt-BR");
    expect(localStorage.getItem("finora.currency")).toBe("BRL");
    expect(document.documentElement).toHaveAttribute("lang", "pt-BR");
    expect(money(123456, "USD", "en-US")).toBe("$1,234.56");
    expect(money(123456, "BRL", "pt-BR")).toMatch(/^R\$\s1\.234,56$/);
    expect(money(123456, "EUR", "en-US")).toBe("€1,234.56");
    expect(parseCents("9,99", "pt-BR")).toBe(999);
    expect(parseCents("1.234", "en-US")).toBe(0);
  });

  it("filters by search, category, type and period and supports pagination", async () => {
    open("/transactions");
    const control = (name: string) => screen.getByRole("combobox", { name });
    const set = (name: string, value: string) => fireEvent.change(control(name), { target: { value } });
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getByText(/^9–16 of/)).toBeInTheDocument();
    set("Category", "software"); set("Type", "expense"); set("Period", "30"); set("Sort by", "largest");
    fireEvent.change(screen.getByRole("textbox", { name: "Search transactions" }), { target: { value: "Linear" } });
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
    expect(screen.getByText("Linear Labs")).toBeInTheDocument();
    set("Type", "income");
    expect(screen.getByText("No transactions found")).toBeInTheDocument();
  });

  it("announces near, reached and exceeded budgets and preserves actual utilization", async () => {
    const base = { name: "Fictitious expense", date: today(), direction: "expense", currency: "USD" } as const;
    const rows: Transaction[] = [
      { ...base, id: "software", category: "software", cents: 48_000 },
      { ...base, id: "operations", category: "operations", cents: 330_000 },
      { ...base, id: "marketing", category: "marketing", cents: 350_000 },
      { ...base, id: "team", category: "team", cents: 399_999 },
    ];
    localStorage.setItem("finora.transactions.v1", JSON.stringify(rows));
    open();
    const software = await screen.findByLabelText("Software", {}, { timeout: 4000 });
    expect(software).toHaveAttribute("aria-valuetext", "80% · $480.00 of $600.00 · Near limit");
    expect(screen.getByText("Limit reached")).toHaveAttribute("role", "status");
    expect(screen.getByText("Over limit")).toHaveAttribute("role", "status");
    expect(screen.getByLabelText("Marketing")).toHaveAttribute("aria-valuetext", "125% · $3,500.00 of $2,800.00 · Over limit");
    expect(screen.getByLabelText("Marketing")).toHaveAttribute("value", "280000");
    expect(screen.getByLabelText("Team")).toHaveAttribute("aria-valuetext", expect.stringContaining("On track"));
  });

  it("validates and applies create, edit and delete to shared dashboard totals", async () => {
    const app = open();
    const total = await screen.findByTestId("income");
    const original = total.textContent;
    fireEvent.click(screen.getByRole("button", { name: "New transaction" }));
    const editor = within(screen.getByRole("dialog"));
    fireEvent.click(editor.getByRole("button", { name: "Save transaction" }));
    expect(editor.getByRole("alert")).toBeInTheDocument();
    fireEvent.change(editor.getByLabelText("Description"), { target: { value: "Fictitious QA entry" } });
    fireEvent.change(editor.getByLabelText(/Amount/), { target: { value: "100.25" } });
    fireEvent.click(editor.getByRole("button", { name: "Save transaction" }));
    expect(total.textContent).not.toBe(original);
    expect(screen.getByText("Transaction added")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "View all" }));
    fireEvent.click(screen.getByRole("button", { name: "Edit · Fictitious QA entry" }));
    const edit = within(screen.getByRole("dialog"));
    fireEvent.change(edit.getByLabelText(/Amount/), { target: { value: "220.30" } });
    fireEvent.click(edit.getByRole("button", { name: "Save transaction" }));
    expect(screen.getByText("+$220.30")).toBeInTheDocument();
    app.unmount();
    open("/transactions");
    expect(screen.getByText("+$220.30")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete · Fictitious QA entry" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
    expect(screen.getByText("Transaction deleted")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Overview" }));
    expect((await screen.findByTestId("income")).textContent).toBe(original);
  });
});

it("reconciles integer cash-flow buckets with the full period and localizes monetary signs", () => {
  const periods = flow([], 30);
  const base = { name: "QA", category: "sales", currency: "USD" } as const;
  const rows: Transaction[] = [
    { ...base, id: "first", date: periods[0].date, direction: "income", cents: 10 },
    { ...base, id: "last", date: today(), direction: "income", cents: 20 },
    { ...base, id: "expense", date: periods[2].end, direction: "expense", category: "software", cents: 1 },
  ];
  const buckets = flow(rows, 30);
  expect(buckets[0].income).toBe(10);
  expect(buckets[1].income).toBe(0);
  expect(buckets[2].expense).toBe(1);
  expect(buckets[5].income).toBe(20);
  expect(buckets.reduce((sum, bucket) => sum + bucket.net, 0)).toBe(29);
  expect(summarize(rows.filter(row => inPeriod(row, 30)))).toEqual({ income: 30, expense: 1, net: 29 });
  expect(money(-123456, "BRL", "pt-BR")).toMatch(/^-R\$\s1\.234,56$/);
  expect(money(29, "EUR", "en-US", "exceptZero")).toBe("+€0.29");
});
