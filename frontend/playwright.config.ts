import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:8092";

export default defineConfig({
  metadata: { screenDir: process.env.BOLO_SCREEN_DIR },
  testDir: "tests/e2e",
  timeout: 30_000,
  workers: 1,
  use: { baseURL, ...devices["Pixel 7"], browserName: "chromium" },
  webServer: process.env.E2E_BASE_URL ? undefined : { command: "./e2e-server.sh", url: `${baseURL}/api/health`, reuseExistingServer: false, timeout: 60_000 },
});
