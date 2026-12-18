import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Chatbot } from "../src/client";
import {
  getClientUiOptions,
  isClientBusy,
  isValidMessageContent,
  subscribeToClientMessages,
} from "../src/client_bridge";
import { ConversationStore } from "../src/conversation_store";
import type { ChatbotOptions, Message } from "../src/types";

const botId = "bot-1";
const conversationId = "conversation-1";
const endpoint = "https://api.example.test";
const userMessage: Message = { id: "message-1", role: "user", content: "Hello", created_at: "2026-12-09T00:00:00Z" };
const assistantMessage: Message = { ...userMessage, id: "message-2", role: "assistant", content: "Hi" };
const pair = { user_message: userMessage, assistant_message: assistantMessage };
const bots: Chatbot[] = [];

function token(claims: Record<string, unknown> = {}): string {
  const payload = btoa(JSON.stringify({ bot_id: botId, session_kind: "anonymous", exp: Date.now() / 1000 + 900, ...claims }));
  return `header.${payload.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "")}.signature`;
}

function authenticatedToken(claims: Record<string, unknown> = {}): string {
  return token({ session_kind: "authenticated", external_user_id: "visitor", exp: Date.now() / 1000 + 1200, ...claims });
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function makeBot(options: Partial<ChatbotOptions> = {}): Chatbot {
  const bot = new Chatbot({ endpoint, bot_id: botId, token: token(), ...options });
  bots.push(bot);
  return bot;
}

function cache(external_user_id = "visitor") {
  return new ConversationStore({ endpoint, bot_id: botId, session_kind: "authenticated", external_user_id });
}

function initialFetch(history: Message[] = []) {
  return vi.fn<typeof fetch>()
    .mockImplementationOnce(async () => json(201, { conversation_id: conversationId, bot_id: botId }))
    .mockImplementationOnce(async () => json(200, history));
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-09T00:00:00Z"));
  const values = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => { values.set(key, value); },
    removeItem: (key: string) => { values.delete(key); },
  });
});

afterEach(() => {
  for (const bot of bots.splice(0)) { bot.destroy(); }
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("Chatbot initialization and messages", () => {
  it("keeps headless imports usable and reports unavailable widget operations in Node", () => {
    const bot = makeBot();
    expect(() => bot.mount("#chatbot")).toThrow("requires a browser document");
    for (const change of [() => bot.open(), () => bot.close(), () => bot.toggle()]) {
      expect(change).toThrow("Mount the chat widget first");
    }
    bot.destroy();
    expect(() => bot.mount("#chatbot")).toThrow("destroyed");
  });

  it("rejects malformed tokens and conflicting bot or conversation hints before making requests", () => {
    expect(() => makeBot({ token: "not-a-jwt" })).toThrow("configured bot");
    expect(() => makeBot({ token: token({ bot_id: "another-bot" }) })).toThrow("configured bot");
    expect(() => makeBot({ token: authenticatedToken({ user_id: "platform-user" }) })).toThrow("session claims");
    expect(() => makeBot({
      token: authenticatedToken({ conversation_id: conversationId }), conversation_id: "other",
    })).toThrow("token scope");
  });

  it("validates and trims conversation_id and rejects anonymous conversation resumption with INVALID_REQUEST", () => {
    for (const blankId of ["", "   "]) {
      let caught: unknown;
      try {
        makeBot({ token: authenticatedToken(), conversation_id: blankId });
      } catch (error) {
        caught = error;
      }
      expect(caught).toMatchObject({ name: "ChatbotError", code: "INVALID_REQUEST" });
    }

    for (const anonConversationId of [conversationId, "   "]) {
      let caught: unknown;
      try {
        makeBot({ conversation_id: anonConversationId });
      } catch (error) {
        caught = error;
      }
      expect(caught).toMatchObject({ name: "ChatbotError", code: "INVALID_REQUEST" });
    }

    const padded = makeBot({
      token: authenticatedToken({ conversation_id: conversationId }),
      conversation_id: `  ${conversationId}  `,
    });
    expect(padded.conversation_id).toBe(conversationId);

    for (const invalidOptions of [
      { endpoint: "   " },
      { bot_id: "   " },
      { token: "   " },
    ]) {
      let caught: unknown;
      try {
        makeBot(invalidOptions);
      } catch (error) {
        caught = error;
      }
      expect(caught).toMatchObject({ name: "ChatbotError", code: "INVALID_REQUEST" });
    }
  });

  it("creates once, loads history, and coalesces concurrent initialization through the queue", async () => {
    const fetchMock = initialFetch([userMessage]);
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    const created = vi.fn();
    bot.on("conversation_created", created);
    await Promise.all([bot.initialize(), bot.initialize()]);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(bot.conversation_id).toBe(conversationId);
    expect(bot.messages).toEqual([userMessage]);
    expect(created).toHaveBeenCalledTimes(1);
    expect(created).toHaveBeenCalledWith({ conversation_id: conversationId });
  });

  it("initializes automatically, appends the returned pair, and emits messages in order", async () => {
    const fetchMock = initialFetch().mockImplementationOnce(async () => json(200, pair));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    const received = vi.fn();
    bot.on("message", received);
    await expect(bot.send_message("Hello")).resolves.toEqual(pair);
    expect(bot.messages).toEqual([userMessage, assistantMessage]);
    expect(received.mock.calls.map(([message]) => message)).toEqual([userMessage, assistantMessage]);
    expect(JSON.parse(String(fetchMock.mock.calls[2]?.[1]?.body))).toEqual({
      content: "Hello",
      request_id: expect.stringMatching(/^[\da-f-]{36}$/),
    });
  });

  it("reuses an explicit ID and adds a replayed pair to the transcript only once", async () => {
    const fetchMock = initialFetch()
      .mockRejectedValueOnce(new TypeError("response was lost"))
      .mockImplementation(async () => json(200, pair));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    const received = vi.fn();
    bot.on("message", received);
    const requestId = "a51d47d9-775b-4ce6-9217-1f62fbd6bf64";

    await expect(bot.send_message("Hello", requestId)).rejects.toMatchObject({ code: "NETWORK_ERROR" });
    await expect(bot.send_message("Hello", requestId)).resolves.toEqual(pair);
    await expect(bot.send_message("Hello", requestId)).resolves.toEqual(pair);

    for (const [, request] of fetchMock.mock.calls.slice(2)) {
      expect(JSON.parse(String(request?.body))).toEqual({ content: "Hello", request_id: requestId });
    }
    expect(bot.messages).toEqual([userMessage, assistantMessage]);
    expect(received.mock.calls.map(([message]) => message)).toEqual([userMessage, assistantMessage]);
  });

  it.each([
    { label: "empty", content: "" },
    { label: "whitespace", content: " \n " },
    { label: "too long", content: "x".repeat(4001) },
  ])("rejects $label messages before making a request", async ({ content }) => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    const failure = vi.fn();
    bot.on("error", failure);
    await expect(bot.send_message(content)).rejects.toMatchObject({ code: "INVALID_MESSAGE" });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(failure).toHaveBeenCalledTimes(1);
  });

  it("accepts 4000 Unicode code points and serializes sends before conversation reset", async () => {
    const fetchMock = initialFetch()
      .mockImplementationOnce(async () => json(200, pair))
      .mockImplementationOnce(async () => json(200, pair))
      .mockImplementationOnce(async () => json(201, { conversation_id: "new-conversation" }));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    await Promise.all([bot.send_message("😀".repeat(4000)), bot.send_message("next"), bot.clear_conversation()]);
    expect(fetchMock.mock.calls.map(([url, init]) => `${init?.method} ${url}`)).toEqual([
      `POST ${endpoint}/api/v1/conversations`,
      `GET ${endpoint}/api/v1/conversations/${conversationId}/messages`,
      `POST ${endpoint}/api/v1/conversations/${conversationId}/messages`,
      `POST ${endpoint}/api/v1/conversations/${conversationId}/messages`,
      `POST ${endpoint}/api/v1/conversations`,
    ]);
    expect(bot.conversation_id).toBe("new-conversation");
    expect(bot.messages).toEqual([]);
  });

  it("preserves prior messages and conversation when a send or reset fails", async () => {
    const fetchMock = initialFetch([userMessage])
      .mockRejectedValueOnce(new TypeError("offline"))
      .mockImplementationOnce(async () => json(429, { error: { code: "RATE_LIMITED" } }));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    await bot.initialize();
    await expect(bot.send_message("next")).rejects.toMatchObject({ code: "NETWORK_ERROR" });
    await expect(bot.clear_conversation()).rejects.toMatchObject({ code: "RATE_LIMITED" });
    expect(bot.conversation_id).toBe(conversationId);
    expect(bot.messages).toEqual([userMessage]);
  });

  it("preserves send order when a busy observer starts another send", async () => {
    let finishSecondResponse!: (response: Response) => void;
    const secondResponse = new Promise<Response>((resolve) => { finishSecondResponse = resolve; });
    const fetchMock = initialFetch()
      .mockImplementationOnce(async () => json(200, pair))
      .mockReturnValueOnce(secondResponse);
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    await bot.initialize();

    const busyStates: boolean[] = [];
    let followUp: ReturnType<Chatbot["send_message"]> | undefined;
    const unsubscribe = subscribeToClientMessages(bot, {
      render: vi.fn(),
      announce: vi.fn(),
      onBusyChange: (busy) => {
        busyStates.push(busy);
        if (busy && !followUp) {
          followUp = bot.send_message("second");
        }
      },
    });

    const first = bot.send_message("first");
    try {
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(4));
      const sent = fetchMock.mock.calls.slice(2).map(([, request]) => JSON.parse(String(request?.body)));
      expect(sent.map(({ content }) => content)).toEqual(["first", "second"]);
      expect(sent[0]?.request_id).not.toBe(sent[1]?.request_id);
      expect(isClientBusy(bot)).toBe(true);
      expect(busyStates).toEqual([true]);
    } finally {
      finishSecondResponse(json(200, pair));
      await Promise.all([first, followUp]);
      unsubscribe();
    }
    expect(isClientBusy(bot)).toBe(false);
    expect(busyStates).toEqual([true, false]);
  });

  it("empties local messages on reset even if the returned ID is unchanged", async () => {
    vi.stubGlobal("fetch", initialFetch([userMessage])
      .mockImplementationOnce(async () => json(201, { conversation_id: conversationId })));
    const bot = makeBot();
    await bot.initialize();
    await bot.clear_conversation();
    expect(bot.messages).toEqual([]);
  });

  it("does not create a second conversation when history loading fails transiently", async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockImplementationOnce(async () => json(201, { conversation_id: conversationId }))
      .mockRejectedValueOnce(new TypeError("offline"))
      .mockImplementationOnce(async () => json(200, [userMessage]));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    await expect(bot.initialize()).rejects.toMatchObject({ code: "NETWORK_ERROR" });
    await bot.initialize();
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(bot.messages).toEqual([userMessage]);
  });

  it("isolates subscriber failures from successful message persistence", async () => {
    vi.stubGlobal("fetch", initialFetch().mockImplementationOnce(async () => json(200, pair)));
    const bot = makeBot();
    bot.on("message", () => { throw new Error("subscriber failed"); });
    const observer = vi.fn();
    bot.on("message", observer);
    await expect(bot.send_message("Hello")).resolves.toEqual(pair);
    expect(observer).toHaveBeenCalledTimes(2);
    expect(bot.messages).toEqual([userMessage, assistantMessage]);
  });

  it("publishes complete transcript snapshots and announces live assistant replies only", async () => {
    const history = { ...assistantMessage, id: "earlier-reply" };
    vi.stubGlobal("fetch", initialFetch([history]).mockImplementationOnce(async () => json(200, pair)));
    const theme = { primary_color: "#2563eb" };
    const bot = makeBot({
      initially_open: true,
      welcome_message: "Welcome!",
      placeholder: "Ask anything...",
      theme,
    });
    expect("subscribeToMessages" in bot).toBe(false);
    const uiOptions = getClientUiOptions(bot);
    expect(uiOptions).toEqual({
      initially_open: true,
      welcome_message: "Welcome!",
      placeholder: "Ask anything...",
      theme: { primary_color: "#2563eb" },
    });
    theme.primary_color = "#000000";
    expect(getClientUiOptions(bot)?.theme).toEqual({ primary_color: "#2563eb" });

    const render = vi.fn<(messages: readonly Message[]) => void>();
    const announce = vi.fn();
    const onError = vi.fn();
    const busyStates: boolean[] = [];
    subscribeToClientMessages(bot, {
      render: () => { throw new Error("renderer failed"); },
      announce: vi.fn(),
    });
    const unsubscribe = subscribeToClientMessages(bot, {
      render,
      announce,
      onError,
      onBusyChange: (busy) => { busyStates.push(busy); },
    });

    const init = bot.initialize();
    expect(isClientBusy(bot)).toBe(true);
    await init;
    expect(isClientBusy(bot)).toBe(false);
    expect(render).toHaveBeenLastCalledWith([history]);
    expect(announce).not.toHaveBeenCalled();
    render.mockClear();

    await bot.send_message("Hello");
    expect(render).toHaveBeenCalledTimes(1);
    expect(render).toHaveBeenCalledWith([history, userMessage, assistantMessage]);
    expect(announce.mock.calls).toEqual([[assistantMessage]]);
    expect(busyStates).toEqual([true, false, true, false]);

    await expect(bot.send_message(" ")).rejects.toMatchObject({ code: "INVALID_MESSAGE" });
    expect(onError).toHaveBeenCalledTimes(1);
    expect(onError).toHaveBeenCalledWith(expect.objectContaining({ code: "INVALID_MESSAGE" }));

    expect(isValidMessageContent("😀".repeat(4000))).toBe(true);
    expect(isValidMessageContent("😀".repeat(4001))).toBe(false);
    expect(isValidMessageContent(" \n ")).toBe(false);

    unsubscribe();
    bot.destroy();
    const afterDestroy = subscribeToClientMessages(bot, { render, announce, onError });
    afterDestroy();
    expect(getClientUiOptions(bot)).toBeUndefined();
    expect(isClientBusy(bot)).toBe(false);
    expect(render).toHaveBeenCalledTimes(1);
  });
});

describe("Chatbot authenticated resumption", () => {
  it("restores the token actor's cached ID and requests a fresh scoped host token", async () => {
    cache().setConversationId(conversationId);
    const provider = vi.fn().mockResolvedValue(authenticatedToken({ conversation_id: conversationId }));
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () => json(200, [userMessage]));
    vi.stubGlobal("fetch", fetchMock);
    // @ts-expect-error Identity is derived from token claims even for untyped JS callers.
    const bot = makeBot({ token: authenticatedToken({ exp: Date.now() / 1000 + 900 }), external_user_id: "untrusted-other-user", token_provider: provider });
    await bot.initialize();
    expect(provider).toHaveBeenCalledTimes(1);
    expect(provider).toHaveBeenCalledWith({ bot_id: botId, conversation_id: conversationId });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[0]).toBe(`${endpoint}/api/v1/conversations/${conversationId}/messages`);
    expect(bot.messages).toEqual([userMessage]);
    expect(cache("untrusted-other-user").conversationId).toBeUndefined();
  });

  it("supports platform actors and explicit conversation scope", async () => {
    const claims = { external_user_id: null, user_id: "platform-user", conversation_id: conversationId };
    const provider = vi.fn().mockResolvedValue(authenticatedToken(claims));
    vi.stubGlobal("fetch", vi.fn<typeof fetch>().mockImplementation(async () => json(200, [])));
    const bot = makeBot({ token: authenticatedToken({ ...claims, exp: Date.now() / 1000 + 900 }), token_provider: provider });
    await bot.initialize();
    expect(bot.conversation_id).toBe(conversationId);
    expect(provider).toHaveBeenCalledWith({ bot_id: botId, conversation_id: conversationId });
  });

  it("requires the host provider for fresh authenticated initialization", async () => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({ token: authenticatedToken() });
    await expect(bot.initialize()).rejects.toMatchObject({ code: "UNAUTHORIZED" });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    { conversation_id: undefined },
    { external_user_id: "another-actor" },
    { bot_id: "another-bot" },
    { conversation_id: "another-conversation" },
    { exp: 0 },
  ])("rejects a replacement with incorrect scope or expiry %j", async (claims) => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({
      token: authenticatedToken(), conversation_id: conversationId,
      token_provider: async () => authenticatedToken({ conversation_id: conversationId, ...claims, jti: "replacement" }),
    });
    await expect(bot.initialize()).rejects.toMatchObject({ code: "UNAUTHORIZED" });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("clears busy state when authenticated initialization's host callback times out", async () => {
    const provider = vi.fn().mockImplementation(() => new Promise<string>(() => {}));
    const bot = makeBot({ token: authenticatedToken(), token_provider: provider, request_timeout_ms: 25 });
    const initializing = expect(bot.initialize()).rejects.toMatchObject({ code: "NETWORK_ERROR" });
    expect(isClientBusy(bot)).toBe(true);
    await vi.advanceTimersByTimeAsync(25);
    await initializing;
    expect(isClientBusy(bot)).toBe(false);
    expect(provider).toHaveBeenCalledOnce();
  });

  it("obtains an unbound host token when resetting a resumed conversation", async () => {
    const provider = vi.fn()
      .mockResolvedValueOnce(authenticatedToken({ conversation_id: conversationId }))
      .mockResolvedValueOnce(authenticatedToken({ jti: "new-unbound-token" }));
    const fetchMock = vi.fn<typeof fetch>()
      .mockImplementationOnce(async () => json(200, [userMessage]))
      .mockImplementationOnce(async () => json(201, { conversation_id: "new-conversation" }));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({ token: authenticatedToken({ exp: Date.now() / 1000 + 900 }), conversation_id: conversationId, token_provider: provider });
    await bot.initialize();
    await bot.clear_conversation();
    expect(provider.mock.calls.map(([context]) => context)).toEqual([
      { bot_id: botId, conversation_id: conversationId }, { bot_id: botId },
    ]);
    expect(bot.conversation_id).toBe("new-conversation");
    expect(bot.messages).toEqual([]);
  });

  it("forgets a rejected cached ID without silently creating a new conversation", async () => {
    cache().setConversationId(conversationId);
    vi.stubGlobal("fetch", vi.fn<typeof fetch>().mockImplementation(async () => json(404, { error: { code: "CONVERSATION_NOT_FOUND" } })));
    const bot = makeBot({ token: authenticatedToken(), token_provider: async () => authenticatedToken({ conversation_id: conversationId }) });
    await expect(bot.initialize()).rejects.toMatchObject({ code: "CONVERSATION_NOT_FOUND" });
    expect(bot.conversation_id).toBeUndefined();
    expect(cache().conversationId).toBeUndefined();
  });
});

describe("Chatbot session lifecycle", () => {
  it("clears anonymous state on rejection and prevents renewal or further requests", async () => {
    const provider = vi.fn();
    const fetchMock = initialFetch([userMessage])
      .mockImplementationOnce(async () => json(401, { error: { code: "SESSION_INACTIVE" } }));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({ token_provider: provider });
    await bot.initialize();
    await expect(bot.send_message("Hello")).rejects.toMatchObject({ code: "SESSION_INACTIVE" });
    expect(bot.messages).toEqual([]);
    expect(bot.conversation_id).toBeUndefined();
    await expect(bot.initialize()).rejects.toMatchObject({ code: "UNAUTHORIZED" });
    expect(provider).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("expires idle anonymous state without an HTTP request", async () => {
    const fetchMock = initialFetch([userMessage]);
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    const errors = vi.fn();
    bot.on("error", errors);
    await bot.initialize();
    await vi.advanceTimersByTimeAsync(900_000);
    expect(bot.messages).toEqual([]);
    expect(bot.conversation_id).toBeUndefined();
    expect(errors).toHaveBeenCalledTimes(1);
    expect(errors).toHaveBeenCalledWith(expect.objectContaining({ code: "TOKEN_EXPIRED" }));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("rechecks the renewed token rather than expiring an active anonymous session early", async () => {
    const fetchMock = initialFetch()
      .mockImplementationOnce(async () => json(200, { session_token: token({ exp: Date.now() / 1000 + 900 }) }))
      .mockImplementationOnce(async () => json(200, pair));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({ token: token({ exp: Date.now() / 1000 + 120 }) });
    await bot.initialize();
    await vi.advanceTimersByTimeAsync(61_000);
    await bot.send_message("Hello");
    await vi.advanceTimersByTimeAsync(59_000);
    expect(bot.conversation_id).toBe(conversationId);
    expect(bot.messages).toEqual([userMessage, assistantMessage]);
    await vi.advanceTimersByTimeAsync(841_000);
    expect(bot.conversation_id).toBeUndefined();
  });

  it("ends anonymously once without asking the host provider for a token", async () => {
    const provider = vi.fn();
    const fetchMock = initialFetch([userMessage])
      .mockImplementationOnce(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({ token_provider: provider });
    await bot.initialize();
    await Promise.all([bot.end_session(), bot.end_session()]);
    expect(bot.messages).toEqual([]);
    expect(fetchMock.mock.calls[2]?.[1]?.method).toBe("DELETE");
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(provider).not.toHaveBeenCalled();
    await expect(bot.send_message("Hello")).rejects.toMatchObject({ code: "UNAUTHORIZED" });
  });

  it("retains the authenticated resumption hint after end and destroy", async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockImplementationOnce(async () => json(200, [userMessage]))
      .mockImplementationOnce(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({ token: authenticatedToken(), conversation_id: conversationId, token_provider: async () => authenticatedToken({ conversation_id: conversationId }) });
    await bot.initialize();
    await bot.end_session();
    bot.destroy();
    expect(bot.messages).toEqual([]);
    expect(bot.conversation_id).toBeUndefined();
    expect(cache().conversationId).toBe(conversationId);
  });

  it("retries a failed End chat without restoring local state or renewing the token", async () => {
    const fetchMock = initialFetch([userMessage])
      .mockRejectedValueOnce(new TypeError("offline"))
      .mockImplementationOnce(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const provider = vi.fn();
    const bot = makeBot({ token_provider: provider });
    await bot.initialize();
    const first = bot.end_session();
    expect(bot.end_session()).toBe(first);
    await expect(first).rejects.toMatchObject({ code: "NETWORK_ERROR" });
    expect(bot.messages).toEqual([]);
    await expect(bot.initialize()).rejects.toMatchObject({ code: "UNAUTHORIZED" });

    const retry = bot.end_session();
    expect(retry).not.toBe(first);
    expect(bot.end_session()).toBe(retry);
    await expect(retry).resolves.toBeUndefined();
    expect(bot.end_session()).toBe(retry);
    expect(bot.messages).toEqual([]);
    expect(fetchMock.mock.calls.slice(2).map(([, init]) => init?.method)).toEqual(["DELETE", "DELETE"]);
    expect(provider).not.toHaveBeenCalled();
  });

  it("ignores history arriving after destroy and removes all listeners", async () => {
    let finish!: (response: Response) => void;
    const history = new Promise<Response>((resolve) => { finish = resolve; });
    const fetchMock = vi.fn<typeof fetch>()
      .mockImplementationOnce(async () => json(201, { conversation_id: conversationId }))
      .mockReturnValueOnce(history);
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    const errors = vi.fn();
    bot.on("error", errors);
    const initializing = bot.initialize();
    const rejected = expect(initializing).rejects.toMatchObject({ code: "INVALID_REQUEST" });
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    const signal = fetchMock.mock.calls[1]![1]!.signal!;
    expect(signal.aborted).toBe(false);
    bot.destroy();
    bot.destroy();
    expect(signal.aborted).toBe(true);
    finish(json(200, [userMessage]));
    await rejected;
    expect(bot.messages).toEqual([]);
    expect(bot.conversation_id).toBeUndefined();
    expect(errors).not.toHaveBeenCalled();
    expect(() => bot.on("message", vi.fn())).toThrow("destroyed");
  });

  it("rejects an in-flight token_provider immediately on destroy", async () => {
    const provider = vi.fn().mockImplementation(() => new Promise<string>(() => {}));
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({
      token: authenticatedToken(),
      token_provider: provider,
      request_timeout_ms: 60_000,
    });
    const initializing = bot.initialize();
    await vi.waitFor(() => expect(provider).toHaveBeenCalledTimes(1));
    bot.destroy();
    await expect(initializing).rejects.toMatchObject({
      code: "INVALID_REQUEST",
      message: "The chatbot has been destroyed.",
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not use a host token arriving after End chat", async () => {
    let finish!: (token: string) => void;
    const provider = vi.fn().mockImplementation(() => new Promise<string>((resolve) => { finish = resolve; }));
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot({ token: authenticatedToken(), token_provider: provider });
    const initializing = bot.initialize();
    const rejected = expect(initializing).rejects.toMatchObject({ code: "UNAUTHORIZED" });
    await vi.waitFor(() => expect(provider).toHaveBeenCalledTimes(1));
    await bot.end_session();
    finish(authenticatedToken({ jti: "late-token" }));
    await rejected;
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[1]?.method).toBe("DELETE");
  });

  it("does not append a message pair arriving after End chat", async () => {
    let finish!: (response: Response) => void;
    const response = new Promise<Response>((resolve) => { finish = resolve; });
    const fetchMock = initialFetch([userMessage])
      .mockReturnValueOnce(response)
      .mockImplementationOnce(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const bot = makeBot();
    const messages = vi.fn();
    bot.on("message", messages);
    await bot.initialize();
    const sending = bot.send_message("next");
    const rejected = expect(sending).rejects.toMatchObject({ code: "UNAUTHORIZED" });
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    await bot.end_session();
    finish(json(200, pair));
    await rejected;
    expect(bot.messages).toEqual([]);
    expect(messages).not.toHaveBeenCalled();
  });
});
