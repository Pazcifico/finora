import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Finance from "./Finance";
import i18n from "./i18n";
import { profileKey } from "./identityApi";

type Call = [string, RequestInit];
const calls: Call[] = [];
const profile = { id: "actor", name: "Fixture", email: "fixture@example.com", active_organization_id: "north" };
let role = "owner";
let account: Record<string, string> | null;
let override: (path: string) => Promise<Response> | undefined;

function renderFinance(section: string) {
  const query = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<I18nextProvider i18n={i18n}><QueryClientProvider client={query}>
    <MemoryRouter initialEntries={["/finance/" + section]}><Routes>
      <Route path="/finance/:section" element={<Finance/>}/>
      <Route path="/login" element={<h1>Login route</h1>}/>
    </Routes></MemoryRouter>
  </QueryClientProvider></I18nextProvider>);
  return query;
}

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
  role = "owner";
  account = { id: "acct", name: "North reserve", kind: "checking", currency: "USD", balance: "25.25", opening_balance: "25.25" };
  override = () => undefined;
  calls.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string, request: RequestInit) => {
    const parsed = new URL(url);
    const path = parsed.pathname.replace("/api/v1", "");
    calls.push([path, request]);
    const special = override(path);
    if (special) return special;
    if (path === "/auth/me") return Response.json(profile);
    if (path === "/organizations") return Response.json([
      { id: "north", name: "North fixture", role }, { id: "south", name: "South fixture", role },
    ]);
    if (path.endsWith("/accounts")) {
      if (request.method === "POST") {
        account = { id: "new", ...JSON.parse(String(request.body)), balance: "50.00" };
        return Response.json(account, { status: 201 });
      }
      return Response.json(path.includes("/north/") && account ? [account] : []);
    }
    if (path.endsWith("/categories")) return Response.json([
      { id: "category", name: "Operations fixture", direction: "expense", icon: "tag", color: "#08775d" },
    ]);
    if (path.endsWith("/transactions")) return Response.json({ items: [], total: 0 });
    if (path.endsWith("/budgets/summary")) return Response.json({ budgets: [], planned: "0", spent: "0", remaining: "0", excess: "0" });
    return Response.json([]);
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("authenticated finance workflow", () => {
  it("creates an account with exact text amounts, CSRF and idempotency", async () => {
    renderFinance("accounts");
    await screen.findByText("North reserve");
    fireEvent.click(screen.getByRole("button", { name: "Add record" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "New reserve" } });
    fireEvent.change(within(dialog).getByLabelText(/Opening balance/), { target: { value: "50.00" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("New reserve")).toBeVisible();
    const request = calls.find(([, init]) => init.method === "POST")?.[1];
    expect(JSON.parse(String(request?.body))).toMatchObject({ name: "New reserve", opening_balance: "50.00" });
    expect(request?.headers).toMatchObject({ "X-Finora-CSRF": "1", "Idempotency-Key": expect.any(String) });
  });

  it("clears the visible ledger while loading an organization with an empty account list", async () => {
    const query = renderFinance("accounts");
    await screen.findByText("North reserve");
    let resolve!: (response: Response) => void;
    override = path => path === "/organizations/south/finance/accounts" ? new Promise(done => { resolve = done; }) : undefined;
    query.setQueryData(profileKey, { ...profile, active_organization_id: "south" });
    await screen.findByText(/South fixture/);
    expect(screen.queryByText("North reserve")).toBeNull();
    await waitFor(() => expect(resolve).toBeDefined());
    resolve(Response.json([]));
    await waitFor(() => expect(screen.queryByText("North reserve")).toBeNull());
  });

  it("hides write controls and CSV import for a member", async () => {
    role = "member";
    renderFinance("categories");
    expect(await screen.findByText("Operations fixture")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Add record" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Archive" })).toBeNull();
    expect(screen.queryByRole("link", { name: "CSV import" })).toBeNull();
  });

  it("redirects on expired authentication", async () => {
    override = path => path === "/auth/me" ? Promise.resolve(Response.json({}, { status: 401 })) : undefined;
    renderFinance("transactions");
    expect(await screen.findByRole("heading", { name: "Login route" })).toBeVisible();
    expect(calls.some(([path]) => path.endsWith("/transactions"))).toBe(false);
  });

  it("shows a recoverable fetch failure with no active write action", async () => {
    override = path => path.endsWith("/accounts") ? Promise.resolve(Response.json({}, { status: 503 })) : undefined;
    renderFinance("accounts");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Could not complete the operation.");
    expect(screen.getByRole("button", { name: "Add record" })).toBeDisabled();
    override = () => undefined;
    fireEvent.click(within(alert).getByRole("button", { name: "Retry connection" }));
    expect(await screen.findByText("North reserve")).toBeVisible();
  });

  it("runs a report as a member and withholds export actions", async () => {
    role = "member";
    override = path => path.endsWith("/reports/query") ? Promise.resolve(Response.json({
      kind: "income_expense", currency: "USD", source: "actual", start: "2026-12-01", end: "2026-12-01",
      revision: "fixture", more: false, comparison: null, trend: [], columns: [], rows: [],
      metrics: [{ key: "income", value: "105.25", previous: null, delta: null, percent: null }],
    })) : undefined;
    renderFinance("reports");
    fireEvent.click(await screen.findByRole("button", { name: "Run report" }));
    expect(await screen.findByText("$105.25")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Download PDF" })).toBeNull();
    expect(calls.some(([path, init]) => path.endsWith("/reports/query") && init.method === "POST")).toBe(true);
  });

  it("rejects a non-CSV file before calling the import endpoint", async () => {
    renderFinance("import");
    fireEvent.change(await screen.findByLabelText(/CSV file/), {
      target: { files: [new File(["fixture"], "fixture.txt", { type: "text/plain" })] },
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(/UTF-8/);
    expect(calls.some(([path, init]) => path.includes("/imports/") && init.method === "POST")).toBe(false);
  });

  it("displays budget utilization and limits member actions", async () => {
    role = "member";
    override = path => path.endsWith("/budgets") ? Promise.resolve(Response.json([{
      id: "budget", name: "Travel fixture", currency: "USD", start_date: "2026-12-01", end_date: "2026-12-31",
      period: "monthly", amount: "100.00", spent: "95.00", remaining: "5.00", excess: "0.00", state: "near",
    }])) : undefined;
    renderFinance("budgets");
    const heading = await screen.findByRole("heading", { name: "Travel fixture" });
    const budget = heading.closest("section");
    expect(budget).toHaveTextContent("$95.00");
    expect(budget).toHaveTextContent("95.00%");
    expect(screen.queryByRole("button", { name: /Add record/ })).toBeNull();
  });

  it("blocks excess decimal precision and sends a corrected budget with an idempotency key", async () => {
    override = path => path.endsWith("/budgets/summary")
      ? Promise.resolve(Response.json({ planned: "0", spent: "0", remaining: "0", excess: "0" }))
      : undefined;
    renderFinance("budgets");
    const create = await screen.findByRole("button", { name: /Add record.*Budget/ });
    await waitFor(() => expect(create).toBeEnabled());
    fireEvent.click(create);
    const dialog = within(screen.getByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Name"), { target: { value: "Valid limit" } });
    fireEvent.change(dialog.getByLabelText("Category"), { target: { value: "category" } });
    fireEvent.change(dialog.getByLabelText("Budget limit"), { target: { value: "100.123" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("Check the dates, amounts and required fields.");
    expect(calls.filter(([, init]) => init.method === "POST")).toHaveLength(0);
    fireEvent.change(dialog.getByLabelText("Budget limit"), { target: { value: "100.12" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await screen.findByText("Changes saved.");
    const write = calls.find(([path, init]) => path.endsWith("/budgets") && init.method === "POST")?.[1];
    expect(JSON.parse(String(write?.body))).toMatchObject({ amount: "100.12", category_id: "category" });
    expect(write?.headers).toMatchObject({ "Idempotency-Key": expect.any(String) });
  });

  it("keeps signed dashboard amounts and large balances precise", async () => {
    override = path => path.endsWith("/dashboard") ? Promise.resolve(Response.json({
      currency: "USD", balance: "90071992547409.93",
      totals: { income: "0.00", expense: "0.01", net: "-0.01" },
      previous: { income: "0.00", expense: "0.00", net: "0.00" },
      flow: [], categories: [], recent: [], accounts: [],
    })) : undefined;
    renderFinance("overview");
    expect(await screen.findByText("$90,071,992,547,409.93", {}, { timeout: 5000 })).toBeVisible();
    expect(screen.getByText("-$0.01")).toBeVisible();
  });

  it("keeps a rejected write editable and retries the same payload with the same key", async () => {
    renderFinance("accounts");
    await screen.findByText("North reserve");
    fireEvent.click(screen.getByRole("button", { name: "Add record" }));
    const dialog = within(screen.getByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Name"), { target: { value: "Retry reserve" } });
    fireEvent.change(dialog.getByLabelText(/Opening balance/), { target: { value: "12.345" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await dialog.findByRole("alert");
    expect(calls.filter(([, init]) => init.method === "POST")).toHaveLength(0);
    fireEvent.change(dialog.getByLabelText(/Opening balance/), { target: { value: "12.34" } });
    override = path => path.endsWith("/accounts") ? Promise.resolve(Response.json({}, { status: 503 })) : undefined;
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    expect(await dialog.findByText("Could not complete the operation.")).toBeVisible();
    expect(dialog.getByLabelText("Name")).toHaveValue("Retry reserve");
    override = () => undefined;
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await screen.findByText("Retry reserve");
    const attempts = calls.filter(([, init]) => init.method === "POST").map(([, init]) => init);
    expect(attempts).toHaveLength(2);
    expect(attempts[1].headers).toEqual(attempts[0].headers);
    expect(attempts[1].body).toEqual(attempts[0].body);
  });

  it("keeps the preview visible when the export snapshot is stale", async () => {
    override = path => {
      if (path.endsWith("/reports/export")) return Promise.resolve(Response.json({}, { status: 409 }));
      if (path.endsWith("/reports/query")) return Promise.resolve(Response.json({
        kind: "income_expense", currency: "USD", source: "actual", start: "2026-12-01", end: "2026-12-01",
        revision: "stale-fixture", more: false, comparison: null, trend: [], columns: [], rows: [],
        metrics: [{ key: "income", value: "105.25", previous: null, delta: null, percent: null }],
      }));
    };
    renderFinance("reports");
    fireEvent.click(await screen.findByRole("button", { name: "Run report" }));
    fireEvent.click(await screen.findByRole("button", { name: "Download PDF" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The record conflicts with current data.");
    expect(screen.getByText("$105.25")).toBeVisible();
    const exportCall = calls.find(([path]) => path.endsWith("/reports/export"))?.[1];
    expect(JSON.parse(String(exportCall?.body))).toMatchObject({ format: "pdf", revision: "stale-fixture" });
    expect(screen.queryByText("Export created.")).toBeNull();
  });

  it("displays invalid import rows without offering confirmation", async () => {
    override = path => path.endsWith("/imports/preview") ? Promise.resolve(Response.json({
      valid: 0, rejected: 1, token: null,
      rows: [{ line: 2, errors: ["invalid_amount"], currency: "USD", description: null, date: null, amount: null }],
    })) : undefined;
    renderFinance("import");
    const input = await screen.findByLabelText("CSV file");
    const csv = "date,description,amount,currency,direction,account_id,category_id,notes\n2026-12-01,invalid,no,USD,expense,acct,category,";
    const file = new File([csv], "bad.csv", { type: "text/csv" });
    Object.defineProperty(file, "arrayBuffer", { value: async () => new TextEncoder().encode(csv).buffer });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(await screen.findByRole("button", { name: "Preview import" }));
    expect(await screen.findByRole("cell", { name: "Invalid amount" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Confirm import" })).toBeNull();
  });

  it("preserves grounded financial data when the model is unavailable", async () => {
    override = path => {
      if (path.endsWith("/intelligence/status")) return Promise.resolve(Response.json({ enabled: true, available: false }));
      if (path.endsWith("/intelligence/conversations")) return Promise.resolve(Response.json([{ id: "chat", title: "Private chat" }]));
      if (path.endsWith("/intelligence/conversations/chat/messages")) return Promise.resolve(Response.json([{
        id: "turn", question: "Account balance", inference: "unavailable",
        answer: {
          kind: "balance", currency: "USD", status: "grounded", basis: "actual", as_of: "2026-12-01",
          start: "2026-12-01", end: "2026-12-01", columns: [], rows: [],
          metrics: [{ key: "balance", value: "25.25", previous: null, delta: null, percent: null }],
        },
      }]));
    };
    renderFinance("intelligence");
    fireEvent.click(await screen.findByRole("button", { name: "Private chat" }, { timeout: 5000 }));
    expect(await screen.findByText("$25.25")).toBeVisible();
    expect(screen.getByText("Financial data is available. The local model could not return a suggestion.")).toBeVisible();
    expect(screen.getByRole("button", { name: /Model unavailable/ })).toBeVisible();
    expect(screen.getByText("Financial sources")).toBeVisible();
  });
});
