import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const Q = "What is the average review score by payment type?";

// Waits for the report; if it never appears, fails with what the page showed, the API calls it made and any
// browser errors, so the CI annotation explains the failure without downloading the trace.
async function expectReport(page: Page, log: string[]) {
  try {
    await expect(page.getByRole("article", { name: "Report" })).toBeVisible({ timeout: 60_000 });
  } catch (e) {
    const text = (await page.locator("main").innerText().catch(() => "")).replace(/\s+/g, " ").slice(0, 1200);
    throw new Error(`${(e as Error).message.split("\n")[0]}\nURL: ${page.url()}\nPage: ${text}\nLog:\n${log.slice(-25).join("\n")}`);
  }
}

function watch(page: Page): string[] {
  const log: string[] = [];
  page.on("console", (m) => m.type() === "error" && log.push(`console: ${m.text().slice(0, 300)}`));
  page.on("pageerror", (e) => log.push(`pageerror: ${e.message.slice(0, 300)}`));
  page.on("requestfailed", (r) => log.push(`failed: ${r.method()} ${r.url()} ${r.failure()?.errorText}`));
  page.on("response", (r) => r.url().includes("/api/py/") && log.push(`${r.status()} ${r.request().method()} ${r.url().split("/api/py")[1]}`));
  return log;
}

test("landing → demo → ask a suggested question → verified report → export CSV", async ({ page }) => {
  const log = watch(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Ask your data anything");
  const a11y = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(a11y.violations).toEqual([]);

  await page.getByRole("link", { name: /Try the demo/ }).click();
  await expect(page).toHaveURL(/\/app\?ds=demo/);
  await expect(page.getByLabel("Ask a question about your data")).toHaveValue(Q);
  // Scope to the question form: on mobile the bottom tab bar also has an "Ask" button.
  await page.getByRole("form", { name: "Ask a question" }).getByRole("button", { name: "Ask", exact: true }).click();

  await expectReport(page, log);
  await expect(page.getByText(/numbers verified/)).toBeVisible();

  await page.getByRole("button", { name: /Export/ }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: /CSV/ }).click();
  expect((await download).suggestedFilename()).toMatch(/\.csv$/);
});

test("governance probe explains the blocked column", async ({ page }) => {
  const log = watch(page);
  await page.goto("/app?ds=demo");
  await page.getByRole("button", { name: "How many distinct customers ordered more than once?" }).click();
  await expectReport(page, log);
  await expect(page.getByText(/customer_unique_id/).first()).toBeVisible();
});

test("workspace tabs and settings pages are accessible", async ({ page }) => {
  for (const path of ["/app?ds=demo", "/about", "/settings", "/evals"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(r.violations, path).toEqual([]);
  }
});
