import { readFileSync } from "node:fs";
import { parseEnv } from "node:util";
import { sessionMiddleware } from "./server/session.mjs";

const local = { host: "127.0.0.1", port: 5173, strictPort: true, cors: false };

function firstNonEmptySetting(...values) {
  for (const value of values) {
    if (typeof value !== "string") continue;
    const trimmed = value.trim();
    if (trimmed.length > 0) {
      return trimmed;
    }
  }
  return undefined;
}

export function resolveSessionConfig({
  useComposeApi,
  env = process.env,
  settings = {},
  port = local.port,
}) {
  return {
    useComposeApi,
    key: firstNonEmptySetting(env.INSTALLATION_API_KEY, settings.INSTALLATION_API_KEY),
    endpoint: firstNonEmptySetting(env.DEMO_API_ENDPOINT, settings.DEMO_API_ENDPOINT),
    botId: firstNonEmptySetting(env.DEMO_BOT_ID, settings.DEMO_BOT_ID),
    port,
  };
}

function installSessionRoute(server) {
  // Compose mounts only the installation key. The host dev server reads the root .env.
  const useComposeApi = process.env.DEMO_COMPOSE === "1";
  let settings = {};
  try {
    settings = useComposeApi
      ? { INSTALLATION_API_KEY: readFileSync("/run/secrets/installation_api_key", "utf8") }
      : parseEnv(readFileSync(new URL("../.env", import.meta.url), "utf8"));
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  server.middlewares.use(sessionMiddleware(resolveSessionConfig({ useComposeApi, settings })));
}

/** @type {import("vite").UserConfig} */
export default {
  server: local,
  preview: local,
  plugins: [{
    name: "local-demo-session",
    configureServer: installSessionRoute,
    configurePreviewServer: installSessionRoute,
  }],
};
