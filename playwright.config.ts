import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  use: { baseURL: "http://127.0.0.1:3100", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "python -m uvicorn main:app --host 127.0.0.1 --port 8100",
      cwd: "services/intelligence",
      url: "http://127.0.0.1:8100/health",
      reuseExistingServer: false,
      env: {
        TIDEFORGE_INTERNAL_ML_MODEL: "off",
        TIDEFORGE_LEDGER_PATH: "../../.local/e2e-ledger.sqlite3",
        TIDEFORGE_API_KEY: "",
      },
    },
    {
      command:
        "npm run start --workspace=apps/web -- --hostname 127.0.0.1 --port 3100",
      url: "http://127.0.0.1:3100",
      reuseExistingServer: false,
      env: {
        TIDEFORGE_INTELLIGENCE_API_URL: "http://127.0.0.1:8100",
        TIDEFORGE_API_KEY: "",
      },
    },
  ],
});
