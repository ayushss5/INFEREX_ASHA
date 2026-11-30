import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:8092";
const browserName = process.env.E2E_BROWSER === "firefox" || process.env.E2E_BROWSER === "webkit"
  ? process.env.E2E_BROWSER : "chromium";

export default defineConfig({
  metadata: { screenDir: process.env.BOLO_SCREEN_DIR },
  testDir: "tests/e2e",
  timeout: 30_000,
  workers: 1,
  use: { baseURL, ...(browserName === "chromium" ? devices["Pixel 7"] : {
    viewport: { width: 393, height: 852 }, hasTouch: true,
  }), browserName, launchOptions: browserName === "firefox" ? {
    firefoxUserPrefs: { "media.navigator.streams.fake": true, "media.navigator.permission.disabled": true },
  } : undefined },
  webServer: process.env.E2E_BASE_URL ? undefined : { command: "./e2e-server.sh", url: `${baseURL}/api/health`, reuseExistingServer: false, timeout: 60_000 },
});
