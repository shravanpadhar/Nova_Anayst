import { defineConfig, devices } from "@playwright/test";

// E2E runs in GitHub Actions only (no local browser downloads on the owner's laptop).
export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  // Dev-server pages compile on first use, so allow slower assertions than the 5 s default.
  expect: { timeout: 15_000 },
  globalSetup: "./e2e/global-setup.ts",
  // In CI also annotate failures on the run ("github") and write an HTML report the workflow uploads on failure.
  reporter: process.env.CI ? [["list"], ["github"], ["html", { open: "never" }]] : "list",
  use: { baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : { command: "npm run dev:all", url: "http://localhost:3000", reuseExistingServer: true, timeout: 120_000 },
});
