import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdir, readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { chromium } from "playwright-core";

const app = process.env.FINORA_QA_WEB ?? "http://localhost:5181";
const api = (process.env.FINORA_QA_API ?? "http://localhost:8081") + "/api/v1";
const out = resolve("qa-artifacts/release");
await mkdir(out, { recursive: true });
const executablePath = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const browser = await chromium.launch({ executablePath });
const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } });
const page = await context.newPage();
const errors = [];
page.on("pageerror", error => errors.push(error.message));
const reviewPassword = process.argv.includes("--prepare-review") ? process.env.FINORA_QA_REVIEW_PASSWORD : undefined;

async function request(method, path, data, expected = 200) {
  const response = await context.request.fetch(api + path, {
    method, data, headers: { Origin: app, "X-Finora-CSRF": "1", "Idempotency-Key": randomUUID() },
  });
  assert.equal(response.status(), expected, method + " " + path);
  return expected === 204 ? undefined : response.json();
}

async function visit(path, title) {
  await page.goto(app + path);
  await page.getByRole("heading", { level: 1, name: title, exact: true }).waitFor();
}

async function accessibility(label) {
  const source = await readFile(new URL("../node_modules/axe-core/axe.min.js", import.meta.url), "utf8");
  const result = await page.evaluate(async code => {
    (0, eval)(code);
    const report = await globalThis.axe.run({
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
    });
    function rgb(value) {
      const match = /^rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)$/.exec(value);
      return match ? [Number(match[1]), Number(match[2]), Number(match[3]), Number(match[4] ?? 1)] : null;
    }
    function luminance([r, g, b]) {
      const linear = byte => {
        const value = byte / 255;
        return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
      };
      return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
    }
    function solidTextContrast(node) {
      if (!node) return null;
      const style = getComputedStyle(node);
      const ink = rgb(node instanceof SVGElement ? style.fill : style.color);
      if (!ink || ink[3] !== 1) return null;
      for (let surface = node; surface; surface = surface.parentElement) {
        const layer = getComputedStyle(surface);
        const paper = rgb(layer.backgroundColor);
        // The select arrow is painted on the right, outside the padded text area.
        const selectArrow = surface === node && node instanceof HTMLSelectElement
          && layer.backgroundImage.startsWith('url("data:image/svg+xml,')
          && layer.backgroundRepeat === "no-repeat" && layer.backgroundSize === "15px auto"
          && Number.parseFloat(layer.paddingRight) >= 21;
        if (!paper || (layer.backgroundImage !== "none" && !selectArrow) || layer.opacity !== "1") return null;
        if (paper[3] === 0) continue;
        if (paper[3] !== 1) return null;
        const colors = [luminance(ink), luminance(paper)].sort((a, b) => a - b);
        return Number(((colors[1] + 0.05) / (colors[0] + 0.05)).toFixed(2));
      }
      return null;
    }
    return {
      passes: report.passes.length,
      manual: report.incomplete.map(({ id, description, nodes }) => ({
        id, description, targets: nodes.map(node => ({
          selector: node.target,
          ratio: id === "color-contrast" && node.target.length === 1 && typeof node.target[0] === "string"
            ? solidTextContrast(document.querySelector(node.target[0]))
            : null,
        })),
      })),
      violations: report.violations.map(({ id, impact, nodes }) => ({ id, impact, targets: nodes.map(node => node.target) })),
    };
  }, source);
  console.log(JSON.stringify({ accessibility: label, ...result }));
}

try {
  if (process.argv.includes("--prepare-review") && (!reviewPassword || reviewPassword.length < 12 || reviewPassword.length > 128)) {
    throw new Error("Supply FINORA_QA_REVIEW_PASSWORD (12–128 characters) for the disposable review account.");
  }
  const email = `release-${randomUUID()}@example.com`;
  const password = randomUUID();
  await visit("/register", "Create account");
  await page.locator("input[name=name]").fill("Release QA");
  await page.locator("input[name=email]").fill(email);
  await page.locator("input[name=password]").fill(password);
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByRole("heading", { name: "Sign in", exact: true }).waitFor();
  await accessibility("login-1440-en-light");
  await page.locator("input[name=email]").fill(email);
  await page.locator("input[name=password]").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/account");

  await page.getByLabel("Organization name").fill("Release synthetic ledger");
  await page.getByRole("button", { name: "Create organization", exact: true }).click();
  const active = page.getByLabel("Active organization");
  await active.getByRole("option", { name: /Release synthetic ledger/ }).waitFor({ state: "attached" });
  const org = await active.inputValue();
  assert.ok(org);
  const finance = "/organizations/" + org + "/finance";
  const date = new Date().toISOString().slice(0, 10);
  const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  async function save(fields, action = "Save") {
    const dialog = page.getByRole("dialog");
    for (const [name, value] of Object.entries(fields)) {
      const field = dialog.locator(`[name="${name}"]`);
      if (await field.evaluate(node => node.tagName === "SELECT")) await field.selectOption(value);
      else await field.fill(value);
    }
    await dialog.getByRole("button", { name: action, exact: true }).click();
    await dialog.waitFor({ state: "hidden" });
  }
  async function add(fields) {
    await page.getByRole("button", { name: /^Add record/ }).click();
    await save(fields);
  }
  const accountsRoute = "**/api/v1/organizations/*/finance/accounts?*";
  await page.route(accountsRoute, route => route.abort("connectionreset"));
  await visit("/finance/accounts", "Financial accounts");
  await page.getByRole("alert").filter({ hasText: "Could not complete the operation." }).waitFor();
  await page.unroute(accountsRoute);
  await page.getByRole("button", { name: "Retry connection", exact: true }).click();
  const opener = page.getByRole("button", { name: "Add record", exact: true });
  await opener.click({ trial: true });
  await opener.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("dialog").waitFor();
  await page.keyboard.press("Tab");
  assert.equal(await page.getByRole("dialog").evaluate(node => node.contains(document.activeElement)), true);
  assert.equal(await page.evaluate(() => {
    const focus = document.activeElement;
    return focus instanceof HTMLElement && focus.matches(":focus-visible")
      && getComputedStyle(focus).outlineStyle !== "none";
  }), true);
  await page.keyboard.press("Escape");
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  assert.equal(await opener.evaluate(node => node === document.activeElement), true);
  await opener.click();
  assert.equal(await page.getByRole("dialog").locator('[name="name"]').evaluate(node => node.checkValidity()), false);
  await page.keyboard.press("Escape");
  await add({name:"Operating fixture",opening_balance:"100"});
  await add({name:"Reserve fixture",opening_balance:"0"});
  const accounts = await request("GET", finance + "/accounts");
  const account = accounts.find(row => row.name === "Operating fixture");
  const reserve = accounts.find(row => row.name === "Reserve fixture");
  await visit("/finance/categories", "Categories");
  await add({name:"Expense fixture",direction:"expense"});
  const categories = await request("GET", finance + "/categories");
  const income = categories.find(row => row.direction === "income").id;
  const expense = categories.find(row => row.name === "Expense fixture").id;
  await visit("/finance/transactions", "Transactions");
  const entry = {account_id:account.id,date};
  await add({...entry,direction:"income",category_id:income,description:"Synthetic revenue",amount:"125.25"});
  await add({...entry,direction:"expense",category_id:expense,description:"Synthetic expense",amount:"19.25"});
  const row = page.getByRole("listitem").filter({hasText:"Synthetic expense"});
  await row.getByRole("button",{name:"Edit",exact:true}).click();
  await save({description:"Edited expense"});
  await page.getByRole("listitem").filter({hasText:"Edited expense"}).getByRole("button",{name:"Cancel record"}).click();
  await save({},"Confirm operation");
  await page.getByLabel("Include cancelled").selectOption("true");
  await page.getByRole("listitem").filter({hasText:"Edited expense"}).getByText(/Cancelled/).waitFor();
  await accessibility("transactions-1440-en-light");
  await visit("/finance/transfers", "Transfers");
  await add({source_id:account.id,destination_id:reserve.id,date,amount:"20",description:"Internal transfer"});
  await visit("/finance/recurrences", "Recurrences");
  await add({direction:"expense",account_id:account.id,category_id:expense,description:"Recurring fixture",amount:"19.25"});
  await page.getByRole("button",{name:"Process due occurrences"}).click();
  await save({},"Confirm operation");
  await page.getByText("1 occurrence(s) posted.",{exact:true}).waitFor();
  await visit("/finance/budgets", "Budgets");
  await add({name:"Budget fixture",category_id:expense,amount:"20"});
  await visit("/finance/goals", "Financial goals");
  await add({name:"Goal fixture",amount:"100",due_date:tomorrow});
  await page.getByRole("button",{name:"Record contribution"}).click();
  await save({amount:"10"});
  await visit("/finance/alerts", "Financial alerts");
  await add({threshold:"80"});
  await page.getByRole("button", { name: "Evaluate alerts", exact: true }).click();
  await save({}, "Confirm operation");
  await page.locator(".finance-list").getByText("Budget near the limit", { exact: true }).first().waitFor();
  await accessibility("alerts-1440-en-light");
  await visit("/finance/planning", "Cash planning");
  await add({name:"Planning fixture",amount:"40",event_date:tomorrow});
  await page.getByRole("heading", { name: "Projected closing balance", exact: true }).waitFor();
  await visit("/finance/scenarios", "Scenario simulator");
  await add({name:"Scenario fixture",income_bps:"1000"});
  await page.getByRole("button",{name:/^Compare/}).click();
  await page.getByRole("heading", { name: "Scenario comparison", exact: true }).waitFor();
  await visit("/finance/calendar", "Financial calendar");
  await page.locator('input[type="month"]').fill(tomorrow.slice(0, 7));
  await page.getByRole("button", { name: /Planning fixture/ }).waitFor();
  await accessibility("calendar-1440-en-light");

  await visit("/finance", "Cash overview");
  await page.getByText("Release synthetic ledger", { exact: false }).first().waitFor();
  await accessibility("dashboard-1440-en-light");
  const navigation = await page.evaluate(() => {
    const timing = performance.getEntriesByType("navigation")[0];
    return { loadMs: timing.loadEventEnd, domMs: timing.domContentLoadedEventEnd };
  });
  console.log(JSON.stringify({ navigation }));
  await visit("/finance/reports", "Financial reports");
  await page.getByRole("button", { name: "Run report", exact: true }).click();
  await page.getByRole("heading", { name: /Report preview/ }).waitFor();
  for (const format of ["PDF", "XLSX", "CSV"]) {
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download " + format, exact: true }).click();
    const file = await download;
    await file.saveAs(resolve(out, file.suggestedFilename()));
  }
  await accessibility("reports-1440-en-light");
  const csv = "date,description,amount,currency,direction,account_id,category_id,notes\n"
    + [date, "Synthetic import", "1.05", "USD", "income", account.id, income, ""].join(",") + "\n";
  await visit("/finance/import", "CSV import");
  await page.locator('input[type="file"]').setInputFiles({
    name:"synthetic.csv",mimeType:"text/csv",buffer:Buffer.from(csv)
  });
  await page.getByRole("button",{name:"Preview import",exact:true}).click();
  await page.getByRole("button",{name:"Confirm import",exact:true}).click();
  const confirmImport = page.getByRole("dialog").getByRole("button",{name:"Confirm import",exact:true});
  const confirmRoute = "**/api/v1/organizations/*/finance/imports/confirm";
  await page.route(confirmRoute, async route => {
    const result = await route.fetch();
    assert.equal(result.status(), 200);
    await route.abort("connectionreset");
  }, { times: 1 });
  await confirmImport.click();
  await page.getByRole("dialog").getByRole("alert").waitFor();
  await confirmImport.click();
  await page.getByText(/1 imported/).waitFor();
  await page.getByText("This batch was already imported.", { exact: true }).waitFor();
  await accessibility("import-1440-en-light");

  await visit("/finance/intelligence", "Finora Intelligence");
  await page.getByRole("button", { name: "New conversation", exact: true }).click();
  await page.getByRole("textbox", { name: "Ask a financial question" }).fill("Summarize my financial performance.");
  const question = page.waitForResponse(response =>
    response.url().includes("/intelligence/conversations/") &&
    response.url().endsWith("/messages") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Send question", exact: true }).click();
  assert.equal((await question).status(), 201);
  await page.getByText("Financial sources", { exact: true }).waitFor();
  await page.getByText("Financial data is available. The local model could not return a suggestion.", { exact: true }).waitFor();
  await page.reload();
  await page.getByText("Financial sources", { exact: true }).waitFor();
  for (const width of [375, 768, 1024, 1440, 1920]) {
    await page.setViewportSize({ width, height: 1050 });
    const overflow = await page.evaluate(() => ({
      width: innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
      offenders: [...document.querySelectorAll("main *")].filter(node => node.getBoundingClientRect().right > innerWidth + 1)
        .slice(0, 8).map(node => [node.tagName, node.className, Math.round(node.getBoundingClientRect().right)])
    }));
    assert.ok(overflow.scrollWidth <= overflow.width, `Horizontal overflow: ${JSON.stringify(overflow)}`);
    await page.screenshot({ path: resolve(out, `intelligence-${width}.png`) });
  }
  await page.setViewportSize({ width: 375, height: 950 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  assert.equal(await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches), true);
  await page.getByRole("button", { name: "Theme", exact: true }).click();
  await page.getByRole("combobox", { name: "Language", exact: true }).selectOption("pt-BR");
  await page.getByText("Fontes financeiras", { exact: true }).waitFor();
  await accessibility("intelligence-375-pt-dark");
  await page.screenshot({ path: resolve(out, "intelligence-375-pt-dark.png") });
  const availability = page.getByRole("button", { name: /Verificar disponibilidade/ });
  const touchTarget = await availability.boundingBox();
  assert.ok(touchTarget && touchTarget.height >= 24 && touchTarget.width >= 24);
  await page.setViewportSize({ width: 768, height: 950 });
  await page.evaluate(() => { document.documentElement.style.zoom = "2"; });
  try {
    assert.equal(await page.evaluate(() =>
      document.documentElement.scrollWidth <= document.documentElement.clientWidth), true);
  } finally {
    await page.evaluate(() => { document.documentElement.style.removeProperty("zoom"); });
  }

  const reader = await browser.newContext();
  try {
    const credentials = { email: `member-${randomUUID()}@example.com`, password: randomUUID() };
    const headers = { Origin: app, "X-Finora-CSRF": "1" };
    const registered = await reader.request.post(api + "/auth/register", {
      headers, data: { ...credentials, name: "Read-only fixture" },
    });
    assert.equal(registered.status(), 202);
    assert.equal((await reader.request.post(api + "/auth/login", { headers, data: credentials })).status(), 204);
    const profile = await (await reader.request.get(api + "/auth/me")).json();
    await request("POST", "/organizations/" + org + "/members", { user_id: profile.id, role: "member" }, 202);
    assert.equal((await reader.request.post(api + "/organizations/" + org + "/select", { headers })).status(), 204);
    const memberPage = await reader.newPage();
    await memberPage.goto(app + "/finance/accounts");
    await memberPage.getByText("Operating fixture", { exact: true }).waitFor();
    assert.equal(await memberPage.getByRole("button", { name: "Add record", exact: true }).count(), 0);
    await memberPage.goto(app + "/finance/import");
    await memberPage.getByText("Your role cannot perform this action.", { exact: true }).waitFor();
  } finally {
    await reader.close();
  }

  const other = await request("POST", "/organizations", { name: "Separate fixture" }, 201);
  await page.getByRole("link", { name: "Conta", exact: true }).click();
  await page.getByRole("combobox", { name: "Organização ativa" }).selectOption(other.id);
  await page.waitForFunction(id =>
    [...document.querySelectorAll("select")].some(select => select.value === id && !select.disabled), other.id);
  await page.getByRole("link", { name: "Área financeira", exact: true }).click();
  await page.getByRole("link", { name: "Finora Intelligence", exact: true }).click();
  await page.getByText("Suas conversas privadas aparecem aqui.", { exact: true }).first().waitFor();
  assert.equal(await page.getByText("Fontes financeiras", { exact: true }).count(), 0);
  await page.getByRole("link", { name: "Conta", exact: true }).click();
  const ancillary = await browser.newContext();
  try {
    const response = await ancillary.request.post(api + "/auth/login", {
      headers: { Origin: app, "X-Finora-CSRF": "1" }, data: { email, password },
    });
    assert.equal(response.status(), 204);
    await page.reload();
    await page.getByRole("listitem").filter({ hasText: "Outra sessão" })
      .getByRole("button", { name: "Revogar sessão", exact: true }).click();
    await page.getByText("Sessão revogada.", { exact: true }).waitFor();
    assert.equal((await ancillary.request.get(api + "/auth/me")).status(), 401);
  } finally {
    await ancillary.close();
  }
  await page.locator("input[name=current_password]").fill(password);
  await page.locator("input[name=new_password]").fill(reviewPassword ?? randomUUID());
  await page.getByRole("button", { name: "Alterar senha", exact: true }).click();
  await page.getByText("Senha alterada. As outras sessões foram revogadas.", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Sair", exact: true }).click();
  await page.waitForURL("**/login");
  assert.equal((await context.request.get(api + "/auth/me")).status(), 401);
  assert.deepEqual(errors, []);
  console.log("Release journey passed.");
  if (reviewPassword) console.log("Manual review account: " + email + " (select Release synthetic ledger).");
} finally {
  await browser.close();
}
