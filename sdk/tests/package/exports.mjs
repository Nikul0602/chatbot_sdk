import assert from "node:assert/strict";
import { createRequire } from "node:module";
import * as esm from "@chatbot-platform/sdk";

const require = createRequire(import.meta.url);
const cjs = require("@chatbot-platform/sdk");

assert.match(import.meta.resolve("@chatbot-platform/sdk"), /\/dist\/index\.js$/);
assert.match(require.resolve("@chatbot-platform/sdk"), /[/\\]dist[/\\]index\.cjs$/);

const claims = { bot_id: "smoke-test", session_kind: "anonymous", exp: Date.now() / 1000 + 900 };
const token = `header.${Buffer.from(JSON.stringify(claims)).toString("base64url")}.signature`;
const options = { endpoint: "http://localhost:8000", bot_id: claims.bot_id, token };

for (const api of [esm, cjs]) {
  assert.deepEqual(Object.keys(api).sort(), ["ApiClient", "Chatbot"]);
  assert.equal(typeof new api.ApiClient(options).createConversation, "function");
  const bot = new api.Chatbot(options);
  for (const method of ["mount", "open", "close", "toggle", "destroy"]) {
    assert.equal(typeof bot[method], "function");
  }
  bot.destroy();
}

const internalPath = "@chatbot-platform/sdk/dist/index.js";
assert.throws(() => require(internalPath), { code: "ERR_PACKAGE_PATH_NOT_EXPORTED" });
await assert.rejects(import(internalPath), { code: "ERR_PACKAGE_PATH_NOT_EXPORTED" });
