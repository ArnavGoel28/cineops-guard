import { defineConfig, devices } from "@playwright/test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

/**
 * Runs the built app and the real API against a throwaway database, on ports of their own.
 *   npm run e2e
 */
const scratch = (process.env.E2E_SCRATCH ??= mkdtempSync(path.join(tmpdir(), "cineops-e2e-"))).replaceAll("\\", "/");
export const PASSWORD = "e2e password 2026";
const python = process.env.PYTHON ?? (process.platform === "win32" ? "venv\\Scripts\\python.exe" : "python");
const blank = Object.fromEntries(["GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GRAFANA_URL", "GRAFANA_API_KEY",
  "GCS_BUCKET", "GCP_PROJECT_ID", "GOOGLE_CLOUD_PROJECT", "SMTP_HOST", "GOOGLE_OAUTH_CLIENT_ID"].map((name) => [name, ""]));

export default defineConfig({
  testDir: "e2e",
  workers: 1, // the journeys share one database
  use: { baseURL: "http://localhost:3200", trace: "retain-on-failure", channel: process.env.CI ? undefined : "chrome" },
  projects: [
    { name: "desktop", use: devices["Desktop Chrome"], testIgnore: /mobile/ },
    { name: "phone", use: devices["Pixel 7"], testMatch: /mobile/ },
  ],
  webServer: [
    {
      command: `${python} -m uvicorn api.main:app --port 8200`, cwd: "..", url: "http://127.0.0.1:8200/health/ready", timeout: 60_000,
      env: {
        ...blank, DATABASE_URL: `sqlite+aiosqlite:///${scratch}/e2e.db`, LOCAL_MEDIA_DIR: `${scratch}/media`, APP_URL: "http://localhost:3200",
        ADMIN_EMAIL: "admin@demo.cineops", ADMIN_PASSWORD: PASSWORD, DEMO_PASSWORD: PASSWORD, SEED_DEMO: "true",
      },
    },
    { command: "npx next build && npx next start --port 3200", url: "http://localhost:3200", timeout: 240_000, env: { API_URL: "http://127.0.0.1:8200" } },
  ],
});
