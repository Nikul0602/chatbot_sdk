import assert from "node:assert/strict";
import { test } from "node:test";
import { sessionMiddleware } from "../server/session.mjs";
import { resolveSessionConfig } from "../vite.config.mjs";

const origin = "http://localhost:5173";
const key = "example-installation-key-for-tests-only";
const botId = "00000000-0000-0000-0000-000000000002";
const settings = { port: 5173, key };
const headers = { host: "localhost:5173", origin };
const ipv4 = { host: "127.0.0.1:5173", origin: "http://127.0.0.1:5173" };

async function invoke(handler, overrides = {}) {
  const result = { headers: {} };
  const req = { method: "POST", url: "/demo/session", headers, ...overrides };
  await handler(req, {
    setHeader(name, value) { result.headers[name] = value; },
    writeHead(status, fields) { result.status = status; Object.assign(result.headers, fields); },
    end(body) { result.json = JSON.parse(body); },
  }, () => { result.next = true; });
  assert.ok(!JSON.stringify(result).includes(key));
  return result;
}

test("the host owns the bot and identity and returns only the SDK session", async () => {
  let sent;
  const handler = sessionMiddleware(settings, async (url, init) => {
    sent = { url, ...init };
    return Response.json({ session_token: "short-lived", bot_id: botId, extra: key });
  });
  const result = await invoke(handler, { body: { external_user_id: "ignored", bot_id: "other" } });
  assert.equal(sent.url, "http://127.0.0.1:8000/api/v1/auth/session_token");
  assert.equal(sent.redirect, "error");
  assert.equal(sent.headers.Authorization, `Bearer ${key}`);
  assert.deepEqual(JSON.parse(sent.body), { bot_id: botId });
  assert.equal(result.status, 200);
  assert.equal(result.headers["Cache-Control"], "no-store");
  assert.deepEqual(result.json, {
    endpoint: "http://127.0.0.1:8000", bot_id: botId, session_token: "short-lived",
  });
});

test("both loopback addresses can start sessions on the host and in Compose", async () => {
  for (const useComposeApi of [false, true]) {
    const handler = sessionMiddleware({ ...settings, useComposeApi }, async () =>
      Response.json({ bot_id: botId, session_token: "short-lived" }));
    for (const address of [headers, ipv4]) {
      const result = await invoke(handler, { headers: address });
      assert.equal(result.status, 200);
      assert.equal(result.json.endpoint, "http://127.0.0.1:8000");
    }
  }
});

test("only same-origin POST can reach token issuance", async () => {
  let calls = 0;
  const handler = sessionMiddleware(settings, async () => { calls++; });
  assert.equal((await invoke(handler, { method: "GET" })).status, 405);
  assert.equal((await invoke(handler, { url: "/" })).next, true);
  for (const invalid of [
    { host: headers.host },
    { ...headers, origin: ipv4.origin },
    { ...ipv4, origin: headers.origin },
    { host: "127.0.0.1:4000", origin: "http://127.0.0.1:4000" },
    { host: "other.example:5173", origin: "http://other.example:5173" },
    { ...headers, origin: "http://localhost:4000" },
    { ...headers, host: "other.example" },
  ]) {
    assert.equal((await invoke(handler, { headers: invalid })).status, 403);
  }
  assert.equal(calls, 0);
});

test("Compose exchanges the key internally and gives the browser a loopback API", async () => {
  let calls = 0;
  const handler = sessionMiddleware({ ...settings, useComposeApi: true }, async (url, init) => {
    calls++;
    assert.equal(url, "http://api:8000/api/v1/auth/session_token");
    assert.equal(init.headers.Authorization, `Bearer ${key}`);
    assert.equal(init.redirect, "error");
    return Response.json({ bot_id: botId, session_token: "short-lived" });
  });
  const internal = { host: "demo:5173", origin: "http://demo:5173" };
  assert.equal((await invoke(handler, { headers: internal })).status, 403);
  const result = await invoke(handler);
  assert.equal(calls, 1);
  assert.equal(result.status, 200);
  assert.deepEqual(result.json, {
    endpoint: "http://127.0.0.1:8000", bot_id: botId, session_token: "short-lived",
  });
  assert.throws(() => sessionMiddleware({
    ...settings, useComposeApi: true, endpoint: "http://api:8000",
  }));
});

test("configuration errors and backend failures keep credentials private", async () => {
  assert.throws(() => sessionMiddleware({ ...settings, endpoint: "https://remote.example" }));
  assert.equal((await invoke(sessionMiddleware({ port: settings.port }))).status, 503);
  for (const request of [
    async () => { throw new Error(key); },
    async () => new Response(key, { status: 401 }),
    async () => Response.json({ bot_id: "wrong", session_token: "token" }),
    async () => Response.json({ bot_id: botId, session_token: key }),
    async () => Response.json({ bot_id: botId }),
  ]) {
    const result = await invoke(sessionMiddleware(settings, request));
    assert.equal(result.status, 502);
    assert.equal(result.headers["Cache-Control"], "no-store");
  }
});

test("resolveSessionConfig trims values and ignores blank environment overrides", () => {
  const resolved = resolveSessionConfig({
    useComposeApi: false,
    env: {
      INSTALLATION_API_KEY: " \n ",
      DEMO_API_ENDPOINT: "   ",
      DEMO_BOT_ID: "",
    },
    settings: {
      INSTALLATION_API_KEY: `  ${key}\r\n`,
      DEMO_API_ENDPOINT: " http://localhost:8000 ",
      DEMO_BOT_ID: ` ${botId} `,
    },
  });
  assert.deepEqual(resolved, {
    useComposeApi: false,
    key,
    endpoint: "http://localhost:8000",
    botId,
    port: 5173,
  });

  const composeResolved = resolveSessionConfig({
    useComposeApi: true,
    env: { DEMO_BOT_ID: "" },
    settings: { INSTALLATION_API_KEY: `${key}\n` },
  });
  assert.deepEqual(composeResolved, {
    useComposeApi: true,
    key,
    endpoint: undefined,
    botId: undefined,
    port: 5173,
  });
});

test("sessionMiddleware matches query strings, IPv6 loopback, and HTTPS origins while normalizing blanks", async () => {
  let sent;
  const handler = sessionMiddleware({
    port: 5173,
    key: `  ${key}\r\n`,
    botId: "   ",
    endpoint: "   ",
  }, async (url, init) => {
    sent = { url, ...init };
    return Response.json({ bot_id: botId, session_token: "short-lived" });
  });

  const queryResult = await invoke(handler, { url: "/demo/session?v=1" });
  assert.equal(queryResult.status, 200);
  assert.equal(sent.url, "http://127.0.0.1:8000/api/v1/auth/session_token");
  assert.equal(sent.headers.Authorization, `Bearer ${key}`);
  assert.deepEqual(JSON.parse(sent.body), { bot_id: botId });

  assert.equal((await invoke(handler, { url: "/demo/session/extra" })).next, true);

  for (const validHeaders of [
    { host: "[::1]:5173", origin: "http://[::1]:5173" },
    { host: "[::1]:5173", origin: "https://[::1]:5173" },
    { host: "localhost:5173", origin: "https://localhost:5173" },
  ]) {
    assert.equal((await invoke(handler, { headers: validHeaders })).status, 200);
  }

  for (const invalidKey of [" ".repeat(32), `${"a".repeat(16)}\n${"b".repeat(16)}`]) {
    assert.equal((await invoke(sessionMiddleware({ port: 5173, key: invalidKey }))).status, 503);
  }

  assert.throws(
    () => sessionMiddleware({ port: 5173, key, botId: "not-a-uuid" }),
    /DEMO_BOT_ID must be a valid UUID/,
  );
});
