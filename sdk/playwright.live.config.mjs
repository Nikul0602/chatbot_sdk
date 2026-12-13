import { defineConfig } from "@playwright/test";
import widgetConfig from "./playwright.config.mjs";

if (process.env.CHATBOT_LIVE_TESTS !== "1") {
  throw new Error("Set CHATBOT_LIVE_TESTS=1 for the disposable live acceptance stack.");
}

const apiPort = Number(process.env.CHATBOT_LIVE_PORT ?? "18080");
if (!Number.isInteger(apiPort) || apiPort < 1 || apiPort > 65535) {
  throw new Error("CHATBOT_LIVE_PORT must be a valid TCP port for the disposable API.");
}

export default defineConfig({
  ...widgetConfig,
  testDir: "./tests/live",
  testMatch: "phase_5.pw.ts",
  outputDir: "./node_modules/.cache/playwright-live",
  workers: 1,
  metadata: { endpoint: `http://127.0.0.1:${apiPort}` },
  webServer: {
    command: `"${process.execPath}" tests/live/phase_5_host.mjs`,
    url: "http://127.0.0.1:3000/",
  },
});
