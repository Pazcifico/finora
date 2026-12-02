import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Account, Credentials } from "./Identity";
import i18n from "./i18n";

const requests = vi.fn();
const profile = { id: "user", name: "Fixture Account", email: "fixture@example.com", active_organization_id: null };

function open(path: string) {
  const query = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={query}><I18nextProvider i18n={i18n}>
    <MemoryRouter initialEntries={[path]}><Routes>
      <Route path="/login" element={<Credentials key="login"/>}/>
      <Route path="/register" element={<Credentials key="register" register/>}/>
      <Route path="/account" element={<Account/>}/>
    </Routes></MemoryRouter>
  </I18nextProvider></QueryClientProvider>);
}
const response = (status: number, body?: unknown) => ({ ok: status < 400, status, json: async () => body });
const fill = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(async () => {
  requests.mockReset();
  localStorage.clear();
  await i18n.changeLanguage("en-US");
  vi.stubGlobal("fetch", requests);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("redirects a missing or expired session to sign in", async () => {
  requests.mockResolvedValue(response(401));
  open("/account");
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  expect(screen.getByText("Sign in to access your account.")).toBeInTheDocument();
});

it("registers generically, signs in with cookies and signs out", async () => {
  requests.mockImplementation((url: string) => {
    if (url.endsWith("/auth/register")) return Promise.resolve(response(202, { status: "accepted" }));
    if (url.endsWith("/auth/me")) return Promise.resolve(response(200, profile));
    if (url.endsWith("/organizations") || url.endsWith("/auth/sessions")) return Promise.resolve(response(200, []));
    return Promise.resolve(response(204));
  });
  open("/register");
  fill("Full name", "Fixture Account");
  fill("Email", "fixture@example.com");
  fill("Password", "Fixture password for tests");
  fireEvent.click(screen.getByRole("button", { name: "Create account" }));
  expect(await screen.findByText("If registration was accepted, you can now sign in.")).toBeInTheDocument();
  fill("Email", "fixture@example.com");
  fill("Password", "Fixture password for tests");
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("Fixture Account")).toBeInTheDocument();
  expect(requests).toHaveBeenCalledWith(expect.stringMatching(/\/auth\/login$/), expect.objectContaining({
    method: "POST", credentials: "include",
    headers: expect.objectContaining({ "X-Finora-CSRF": "1" }),
  }));
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
});

it("reports rejected login without distinguishing account existence", async () => {
  requests.mockResolvedValue(response(401));
  open("/login");
  fill("Email", "fixture@example.com");
  fill("Password", "wrong");
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Unable to sign in with those credentials.");
});
