import { defineConfig, devices } from "@playwright/test";

const isCI = Boolean(process.env.CI);
const pythonCmd = process.env.E2E_PYTHON_CMD ?? (process.platform === "win32" ? ".venv\\Scripts\\python.exe" : "python");

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: isCI ? 1 : 0,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: isCI ? [["github"], ["html", { open: "never" }]] : [["list"]],
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: [
    {
      command: `${pythonCmd} -m uvicorn app.main:app --host 127.0.0.1 --port 8000`,
      cwd: "../backend",
      url: "http://127.0.0.1:8000/api/v1/health/ready",
      reuseExistingServer: !isCI,
      timeout: 60_000,
      env: {
        APP_ENV: "development",
        RATE_LIMIT_ENABLED: "false",
        EMAIL_PROVIDER: "console",
        STORAGE_PROVIDER: "local_private",
        FRONTEND_BASE_URL: "http://127.0.0.1:5173",
        CORS_ORIGINS: "http://127.0.0.1:5173,http://localhost:5173",
      },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5173",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: !isCI,
      timeout: 60_000,
      env: {
        VITE_API_BASE_URL: "http://127.0.0.1:8000/api/v1",
      },
    },
  ],
});
