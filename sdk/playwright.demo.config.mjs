import { defineConfig } from "@playwright/test";
import widgetConfig from "./playwright.config.mjs";

if (process.env.CHATBOT_LIVE_TESTS !== "1") {
  throw new Error("Use the disposable Phase 6 acceptance backend.");
}
const port = Number(process.env.CHATBOT_LIVE_PORT ?? "18080");
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error("Invalid local API port.");
}

export default defineConfig({
  ...widgetConfig,
  testDir: "./tests/live",
  testMatch: "phase_6.pw.ts",
  outputDir: "./node_modules/.cache/playwright-demo",
  webServer: {
    cwd: "../demo",
    command: `"${process.execPath}" node_modules/vite/bin/vite.js preview`,
    url: "http://localhost:5173/",
    env: {
      DEMO_API_ENDPOINT: `http://127.0.0.1:${port}`,
      DEMO_BOT_ID: "00000000-0000-0000-0000-000000000002",
      INSTALLATION_API_KEY: "live-test-installation-key-0000000000000000",
    },
  },
});
