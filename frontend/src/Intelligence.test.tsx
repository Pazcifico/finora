import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, expect, it, vi } from "vitest";
import Intelligence from "./Intelligence";
import i18n from "./i18n";

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

it("sends the selected currency and renders untrusted labels as plain text", async () => {
  await i18n.changeLanguage("en-US");
  const title = "Private chat";
  const label = "<img src=x onerror=alert(1)>";
  const turns: unknown[] = [];
  const fetcher = vi.fn(async (url: string, request: RequestInit) => {
    if (url.endsWith("/status")) return Response.json({ enabled: true, available: true });
    if (new URL(url).pathname.endsWith("/conversations")) return Response.json([{ id: "chat", title }]);
    if (request.method === "POST") {
      expect(JSON.parse(String(request.body))).toEqual({
        question: "Account balance", currency: "BRL", start: null, end: null,
      });
      turns.push({
        id: "turn", question: "Account balance", inference: "local",
        answer: {
          kind: "balance", currency: "BRL", status: "grounded", basis: "actual", as_of: "2026-12-01",
          start: "2026-12-01", end: "2026-12-01", metrics: [], columns: [{ key: "account", type: "text" }],
          rows: [[label]], suggestion: "review_source",
        },
      });
      return Response.json(turns[0], { status: 201 });
    }
    return Response.json(turns);
  });
  vi.stubGlobal("fetch", fetcher);
  const query = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<I18nextProvider i18n={i18n}><QueryClientProvider client={query}>
    <Intelligence org="org" user="user"/>
  </QueryClientProvider></I18nextProvider>);
  fireEvent.click(await screen.findByRole("button", { name: title }));
  fireEvent.change(screen.getByRole("combobox", { name: "Currency" }), { target: { value: "BRL" } });
  fireEvent.change(screen.getByRole("textbox", { name: "Ask a financial question" }), { target: { value: "Account balance" } });
  fireEvent.click(screen.getByRole("button", { name: "Send question" }));
  const table = await screen.findByRole("table");
  expect(within(table).getByText(label)).toBeVisible();
  expect(table.querySelector("img")).toBeNull();
  expect(screen.getByText("Financial sources")).toBeVisible();
});
