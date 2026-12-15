import assert from "node:assert/strict";
import { test } from "node:test";
import { sessionMiddleware } from "../server/session.mjs";

const origin = "http://localhost:5173";
const key = "example-installation-key-for-tests-only";
const botId = "00000000-0000-0000-0000-000000000002";
const settings = { origin, key };
const headers = { host: "localhost:5173", origin };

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

test("only same-origin POST can reach token issuance", async () => {
  let calls = 0;
  const handler = sessionMiddleware(settings, async () => { calls++; });
  assert.equal((await invoke(handler, { method: "GET" })).status, 405);
  assert.equal((await invoke(handler, { url: "/" })).next, true);
  for (const invalid of [{ host: headers.host }, { ...headers, origin: "http://localhost:4000" },
    { ...headers, host: "other.example" }]) {
    assert.equal((await invoke(handler, { headers: invalid })).status, 403);
  }
  assert.equal(calls, 0);
});

test("configuration errors and backend failures keep credentials private", async () => {
  assert.throws(() => sessionMiddleware({ ...settings, endpoint: "https://remote.example" }));
  assert.equal((await invoke(sessionMiddleware({ origin }))).status, 503);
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
