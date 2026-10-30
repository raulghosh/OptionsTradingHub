/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Each service's API runs as its own process; the dev server forwards to it.
    proxy: { "/api/CalendarSpreadsTrading": "http://127.0.0.1:8601" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    unstubGlobals: true,
    setupFiles: ["src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
