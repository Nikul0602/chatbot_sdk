import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/browser",
  testMatch: "**/*.pw.ts",
  outputDir: "./node_modules/.cache/playwright",
  use: { channel: process.env.PLAYWRIGHT_CHANNEL || undefined },
});
