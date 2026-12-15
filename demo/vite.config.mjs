import { readFileSync } from "node:fs";
import { parseEnv } from "node:util";
import { sessionMiddleware } from "./server/session.mjs";

const local = { host: "localhost", port: 5173, strictPort: true, cors: false };

function installSessionRoute(server) {
  // Read the repository settings only in the running Node host, never during build.
  let settings = {};
  try {
    settings = parseEnv(readFileSync(new URL("../.env", import.meta.url), "utf8"));
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  server.middlewares.use(sessionMiddleware({
    key: process.env.INSTALLATION_API_KEY ?? settings.INSTALLATION_API_KEY,
    endpoint: process.env.DEMO_API_ENDPOINT ?? settings.DEMO_API_ENDPOINT,
    botId: process.env.DEMO_BOT_ID ?? settings.DEMO_BOT_ID,
    origin: `http://${local.host}:${local.port}`,
  }));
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
