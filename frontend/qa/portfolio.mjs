import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { chromium } from "playwright-core";

const url = "http://127.0.0.1:4189";
const output = resolve("qa-artifacts/stage9");
await mkdir(output, { recursive: true });
const preview = spawn(process.execPath, [
  "node_modules/vite/bin/vite.js", "preview", "--mode", "portfolio", "--host", "127.0.0.1",
  "--port", "4189", "--strictPort",
], { stdio: "ignore", windowsHide: true });
let browser;
try {
  let ready = false;
  for (let attempt = 0; attempt < 60 && preview.exitCode === null; attempt++) {
    try {
      const response = await fetch(url);
      if (response.ok && (await response.text()).includes("connect-src 'none'")) {
        ready = true;
        break;
      }
    } catch { /* Preview is starting. */ }
    await delay(100);
  }
  assert.ok(ready && preview.exitCode === null, "Portfolio preview failed to start");
  browser = await chromium.launch({ executablePath: process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe" });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1050 } });
  const external = [];
  const errors = [];
  page.on("request", request => {
    const target = new URL(request.url());
    if (target.origin !== url || target.pathname.startsWith("/api/")) external.push(target.href);
  });
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", event => {
    if (event.type() === "error") errors.push(event.text());
  });
  await page.route("**/*", route => new URL(route.request().url()).origin === url
    ? route.continue() : route.abort());

  await page.goto(url);
  await page.getByRole("heading", { name: "Overview", exact: true }).waitFor();
  await page.getByText(/Fictitious data · Simulated operations/).waitFor();
  await page.getByRole("link", { name: "Financial accounts", exact: true }).click();
  await page.getByRole("cell", { name: "Operating account", exact: true }).waitFor();
  for (const [path, heading] of [
    ["categories","Categories"], ["transfers","Transfers"], ["budgets","Budgets"], ["goals","Financial goals"],
    ["alerts","Financial alerts"], ["planning","Cash planning"], ["calendar","Financial calendar"], ["reports","Reports"],
  ]) {
    await page.goto(url + "/" + path);
    await page.getByRole("heading", { name: heading, level: 1, exact: true }).waitFor();
  }
  await page.getByText(/Authenticated access, file exchange/).waitFor();
  await page.goto(url + "/scenarios");
  const initial = await page.locator("tbody").innerText();
  await page.getByLabel("Expected income for the next 30 days").selectOption("120");
  await page.waitForFunction(before => document.querySelector("tbody")?.innerText !== before, initial);

  await page.goto(url + "/transactions");
  await page.getByRole("button", { name: "New transaction", exact: true }).click();
  const dialog = page.getByRole("dialog");
  assert.equal(await dialog.locator('input[type="text"],input:not([type])').count(), 0);
  await dialog.getByRole("button", { name: "Save transaction", exact: true }).click();
  await page.getByText("Finora Studio sample", { exact: true }).waitFor();
  await page.reload();
  await page.getByText("Finora Studio sample", { exact: true }).waitFor();
  await page.goto(url + "/settings");
  await page.getByRole("button", { name: "Restore original demo data" }).click();
  await page.locator(".toast", { hasText: "Original fictitious data restored." }).waitFor();
  await page.goto(url + "/transactions");
  await page.getByRole("table").waitFor();
  assert.equal(await page.getByText("Finora Studio sample", { exact: true }).count(), 0);

  await page.goto(url + "/assistant");
  await page.getByLabel("Choose a sample question").selectOption("Budget");
  await page.getByRole("button", { name: "Show demo answer" }).click();
  await page.getByText(/Budget lines at or above 80%/).waitFor();
  await page.screenshot({ path: resolve(output, "portfolio-assistant.png") });
  await page.goto(url + "/account");
  await page.getByRole("heading", { name: "Page not found", level: 1, exact: true }).waitFor();

  for (const width of [375,768,1024,1440,1920]) {
    await page.setViewportSize({ width, height: 1050 });
    for (const [path, heading] of [["/","Overview"],["/accounts","Financial accounts"],["/assistant","Finora Intelligence"]]) {
      await page.goto(url + path);
      await page.getByRole("heading", { name: heading, level: 1, exact: true }).waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, path + " at " + width);
      if (path === "/") await page.screenshot({ path: resolve(output, "portfolio-" + width + ".png") });
    }
  }
  await page.setViewportSize({ width: 375, height: 1000 });
  await page.getByRole("button", { name: "Open navigation", exact: true }).click();
  await page.getByRole("dialog").getByRole("link", { name: "Financial accounts", exact: true }).click();
  await page.getByRole("cell", { name: "Operating account", exact: true }).waitFor();
  await page.getByRole("button", { name: "Theme", exact: true }).click();
  await page.getByLabel("Language").selectOption("pt-BR");
  await page.getByRole("heading", { name: "Contas financeiras", exact: true }).waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "dark");
  await page.screenshot({ path: resolve(output, "portfolio-375-pt-dark.png") });
  assert.deepEqual(external, []);
  assert.deepEqual(errors, []);
  console.log("Static browser passed navigation, direct routes, fictitious writes/reset, scenario, assistant, locales, themes, five widths, and private network isolation.");
} finally {
  await browser?.close();
  preview.kill();
}
