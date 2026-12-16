import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

const webRoot = __dirname;
const repositoryRoot = path.resolve(webRoot, "..");
const python = path.join(repositoryRoot, ".venv", "Scripts", "python.exe");
process.env.PLAYWRIGHT_BROWSERS_PATH = path.join(webRoot, ".pw-browsers");

export default defineConfig({
  testDir: ".",
  testMatch: ["*.spec.ts"],
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:3000",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `"${python}" -m uvicorn api.main:create_app --factory --host 127.0.0.1 --port 8000`,
      cwd: repositoryRoot,
      url: "http://127.0.0.1:8000/health",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        APP_ENV: "development",
        TRAVERSE_ENV: "development",
        DATABASE_URL: "sqlite:///api/e2e.sqlite3",
        SESSION_SECRET: "development-only-session-secret-for-playwright",
      },
    },
    {
      command: "node node_modules/next/dist/bin/next dev --hostname 127.0.0.1",
      cwd: webRoot,
      url: "http://127.0.0.1:3000",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        NEXT_PUBLIC_API_URL: "http://127.0.0.1:8000",
        NEXT_PUBLIC_APP_ENV: "development",
        NEXT_PUBLIC_TRAVERSE_ENV: "development",
      },
    },
  ],
});
