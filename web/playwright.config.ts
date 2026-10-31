import { defineConfig } from "@playwright/test";

// Smoke tests in real Chrome. Every API request is answered from fixtures with page.route, so
// no Python process or broker credentials are needed.
export default defineConfig({
  testDir: "e2e",
  use: { baseURL: "http://localhost:5173", channel: "chrome" },
  webServer: {
    command: "npm run dev",
    url: "http://localhost:5173",
    reuseExistingServer: true,
  },
});
