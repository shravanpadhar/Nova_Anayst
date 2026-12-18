import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const Q = "What is the average review score by payment type?";

test("landing → demo → ask a suggested question → verified report → export CSV", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Ask your data anything");
  const a11y = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(a11y.violations).toEqual([]);

  await page.getByRole("link", { name: /Try the demo/ }).click();
  await expect(page).toHaveURL(/\/app\?ds=demo/);
  await expect(page.getByLabel("Ask a question about your data")).toHaveValue(Q);
  // Scope to the question form: on mobile the bottom tab bar also has an "Ask" button.
  await page.getByRole("form", { name: "Ask a question" }).getByRole("button", { name: "Ask", exact: true }).click();

  await expect(page.getByRole("article", { name: "Report" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/numbers verified/)).toBeVisible();

  await page.getByRole("button", { name: /Export/ }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: /CSV/ }).click();
  expect((await download).suggestedFilename()).toMatch(/\.csv$/);
});

test("governance probe explains the blocked column", async ({ page }) => {
  await page.goto("/app?ds=demo");
  await page.getByRole("button", { name: "How many distinct customers ordered more than once?" }).click();
  await expect(page.getByRole("article", { name: "Report" })).toBeVisible({ timeout: 60_000 });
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
