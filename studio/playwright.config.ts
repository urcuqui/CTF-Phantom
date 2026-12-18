import { defineConfig, devices } from "@playwright/test";

// The Studio must be built first (`npm run build`); the Python app serves the production bundle.
const FIXTURE = 8766;
const EMPTY = 8767;

export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  timeout: 30_000,
  use: { baseURL: `http://127.0.0.1:${FIXTURE}`, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: [
    { command: `bash tests/e2e/serve.sh fixture ${FIXTURE}`, url: `http://127.0.0.1:${FIXTURE}/api/v1/health`, timeout: 120_000, reuseExistingServer: false },
    { command: `bash tests/e2e/serve.sh empty ${EMPTY}`, url: `http://127.0.0.1:${EMPTY}/api/v1/health`, timeout: 60_000, reuseExistingServer: false },
  ],
});

export const EMPTY_URL = `http://127.0.0.1:${EMPTY}`;
