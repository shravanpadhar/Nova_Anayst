import { defineConfig, devices } from "@playwright/test";

// E2E runs in GitHub Actions only (no local browser downloads on the owner's laptop).
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  // In CI also write an HTML report, which the workflow uploads as an artifact when a test fails.
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : { command: "npm run dev:all", url: "http://localhost:3000", reuseExistingServer: true, timeout: 120_000 },
});
