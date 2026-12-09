/** Opt-in Node acceptance runner against the disposable live backend. No DOM. */
import assert from "node:assert/strict";
import { createHmac, randomUUID } from "node:crypto";
import { Chatbot } from "../../src/client";
import { ApiClient } from "../../src/transport";

if (process.env.CHATBOT_LIVE_TESTS !== "1") {
  throw new Error("Set CHATBOT_LIVE_TESTS=1 explicitly.");
}

const endpoint = process.env.CHATBOT_LIVE_ENDPOINT ?? "http://127.0.0.1:18080";
if (new URL(endpoint).hostname !== "127.0.0.1") {
  throw new Error("The live acceptance server must be bound to loopback.");
}
const bot_id = "00000000-0000-0000-0000-000000000002";
const installationKey = "live-test-installation-key-0000000000000000";
const sessionSecret = "live-test-session-secret-00000000000000000";

// This helper represents the trusted host backend. These fake test secrets
// never enter ChatbotOptions, persisted storage, or SDK request headers.
async function hostToken(actor, conversation_id) {
  const response = await fetch(`${endpoint}/api/v1/auth/session_token`, {
    method: "POST",
    headers: { Authorization: `Bearer ${installationKey}`, "Content-Type": "application/json" },
    body: JSON.stringify({ bot_id, external_user_id: actor, conversation_id }),
  });
  assert.equal(response.status, 200, "trusted host token issuance");
  return (await response.json()).session_token;
}

function shortToken(token) {
  const [header, payload] = token.split(".");
  const claims = JSON.parse(Buffer.from(payload, "base64url").toString());
  claims.exp = Math.floor(Date.now() / 1000) + 20;
  const body = `${header}.${Buffer.from(JSON.stringify(claims)).toString("base64url")}`;
  return `${body}.${createHmac("sha256", sessionSecret).update(body).digest("base64url")}`;
}

const clients = [];
const groups = [];
function passed(name) {
  groups.push(name);
  console.log(`PASS ${name}`);
}

try {
  const token = await hostToken();
  const bot = new Chatbot({ endpoint, bot_id, token });
  clients.push(bot);
  let created = 0;
  const messages = [];
  bot.on("conversation_created", () => { created++; });
  const unsubscribe = bot.on("message", (message) => { messages.push(message.id); });
  await bot.initialize();
  assert.ok(bot.conversation_id);
  assert.equal(bot.messages.length, 0);
  const first = await bot.send_message("ALPHA_ONLY guide?");
  const answer = JSON.parse(first.assistant_message.content);
  assert.ok(answer.bot_a && !answer.bot_b && answer.grounding);
  assert.equal(bot.messages.length, 2);
  assert.equal(messages.length, 2);
  assert.equal(created, 1);
  passed("headless initialize, live send, grounded response, store and typed events");

  const [second, third] = await Promise.all([
    bot.send_message("Second message"), bot.send_message("\u{1f642}".repeat(4000)),
  ]);
  assert.equal(JSON.parse(second.assistant_message.content).history_count, 3);
  assert.equal(JSON.parse(third.assistant_message.content).history_count, 5);
  assert.equal(bot.messages.length, 6);
  assert.equal(messages.length, 6);
  await assert.rejects(bot.send_message(" "), { code: "INVALID_MESSAGE" });
  await assert.rejects(bot.send_message("x".repeat(4001)), { code: "INVALID_MESSAGE" });
  assert.equal(bot.messages.length, 6);
  const oldConversation = bot.conversation_id;
  await bot.clear_conversation();
  assert.notEqual(bot.conversation_id, oldConversation);
  assert.equal(bot.messages.length, 0);
  assert.equal(created, 2);
  unsubscribe();
  await bot.send_message("After reset");
  assert.equal(messages.length, 6);
  passed("serialized concurrent sends, Unicode limit, validation, reset and unsubscribe");

  const api = new ApiClient({ endpoint, bot_id, token });
  await assert.rejects(api.getMessages(randomUUID()), {
    code: "CONVERSATION_NOT_FOUND", status: 404,
  });
  await assert.rejects(bot.send_message("llm-failure"), {
    code: "AI_PROVIDER_ERROR", status: 502,
  });
  assert.equal(bot.messages.length, 2);
  await bot.end_session();
  assert.equal(bot.messages.length, 0);
  assert.equal(bot.conversation_id, undefined);
  await assert.rejects(api.getMessages(oldConversation), {
    code: "SESSION_INACTIVE", status: 401,
  });
  await assert.rejects(bot.send_message("Too late"), { code: "UNAUTHORIZED" });
  await bot.end_session();
  passed("typed 404/502/401 errors, failed-send state preservation and idempotent anonymous end");

  const refresh = new ApiClient({ endpoint, bot_id, token: shortToken(await hostToken()) });
  const refreshedConversation = await refresh.createConversation();
  assert.ok(refreshedConversation.conversation_id);
  await refresh.getMessages(refreshedConversation.conversation_id);
  await refresh.endSession();
  passed("pre-expiry SDK renewal through the live refresh endpoint");

  const saved = new Map();
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      getItem: (key) => saved.get(key) ?? null,
      setItem: (key, value) => { saved.set(key, value); },
      removeItem: (key) => { saved.delete(key); },
    },
  });
  const contexts = [];
  const token_provider = async (context) => {
    contexts.push(context);
    return hostToken("sdk-returning-user", context.conversation_id);
  };
  const authenticated = new Chatbot({
    endpoint, bot_id, token: await hostToken("sdk-returning-user"), token_provider,
  });
  clients.push(authenticated);
  await authenticated.initialize();
  await authenticated.send_message("Save history");
  const retained = authenticated.conversation_id;
  await authenticated.end_session();
  assert.equal(saved.size, 1);
  assert.deepEqual([...saved.values()], [retained]);
  authenticated.destroy();
  const returning = new Chatbot({
    endpoint, bot_id, token: await hostToken("sdk-returning-user"), token_provider,
  });
  clients.push(returning);
  await returning.initialize();
  assert.equal(returning.conversation_id, retained);
  assert.equal(returning.messages.length, 2);
  assert.equal(contexts.at(-1)?.conversation_id, retained);
  await returning.clear_conversation();
  assert.notEqual(returning.conversation_id, retained);
  assert.equal(returning.messages.length, 0);
  assert.equal(contexts.at(-1)?.conversation_id, undefined);
  await returning.end_session();
  passed("authenticated persistence, fresh host authorization, history resumption and unbound reset");

  const rejectedToken = await hostToken();
  const rejected = new Chatbot({ endpoint, bot_id, token: rejectedToken });
  clients.push(rejected);
  await rejected.initialize();
  await new ApiClient({ endpoint, bot_id, token: rejectedToken }).endSession();
  let failure;
  rejected.on("error", (error) => { failure = error; });
  await assert.rejects(rejected.send_message("Revoked"), { code: "SESSION_INACTIVE" });
  assert.equal(failure?.code, "SESSION_INACTIVE");
  assert.equal(rejected.conversation_id, undefined);
  assert.equal(rejected.messages.length, 0);
  rejected.destroy();
  rejected.destroy();
  await assert.rejects(rejected.initialize(), { code: "INVALID_REQUEST" });
  passed("server revocation clears anonymous state; destroy is idempotent and terminal");
  console.log(`PASS all ${groups.length} SDK live acceptance groups`);
} finally {
  for (const client of clients) client.destroy();
  Reflect.deleteProperty(globalThis, "localStorage");
}
