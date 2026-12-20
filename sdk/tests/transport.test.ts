import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiClient } from "../src/transport";

const botId = "00000000-0000-0000-0000-000000000001";
const conversationId = "00000000-0000-0000-0000-000000000002";

function makeToken(
  exp: number,
  sessionKind: "anonymous" | "authenticated" = "authenticated",
  conversation?: string,
): string {
  return makeTokenWithClaims({ exp, session_kind: sessionKind, conversation_id: conversation });
}

function makeTokenWithClaims(claims: Record<string, unknown>): string {
  const payload = btoa(JSON.stringify(claims));
  const encodedPayload = payload.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return `header.${encodedPayload}.signature`;
}

function jsonResponse(status: number, payload: unknown): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function conversationResponse() {
  return {
    conversation_id: conversationId,
    bot_id: botId,
    created_at: "2026-12-06T00:00:00Z",
  };
}

function makeClient(
  overrides: Partial<ConstructorParameters<typeof ApiClient>[0]> = {},
): ApiClient {
  return new ApiClient({
    endpoint: "https://api.example.test/",
    bot_id: botId,
    token: makeToken(Math.floor(Date.now() / 1000) + 900),
    ...overrides,
  });
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("ApiClient request construction", () => {
  it("requests older messages using an exclusive cursor", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(200, []));
    vi.stubGlobal("fetch", fetchMock);
    await makeClient().getMessages(conversationId, { limit: 20, before: botId });
    expect(fetchMock.mock.calls[0]?.[0]).toBe(
      `https://api.example.test/api/v1/conversations/${conversationId}/messages?limit=20&before=${botId}`,
    );
  });

  it("creates conversations with the SDK bearer token and API prefix", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(201, conversationResponse()),
    );
    vi.stubGlobal("fetch", fetchMock);
    const token = makeToken(Math.floor(Date.now() / 1000) + 900);
    const client = makeClient({ token });

    const conversation = await client.createConversation();

    expect(conversation.conversation_id).toBe(conversationId);
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(url).toBe("https://api.example.test/api/v1/conversations");
    expect(init?.method).toBe("POST");
    expect(new Headers(init?.headers).get("Authorization")).toBe(`Bearer ${token}`);
    expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
    expect(init?.body).toBe("{}");
  });

  it("uses the expected paths, methods, and bearer header for chat operations", async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(200, {
        user_message: {
          id: "user-message",
          role: "user",
          content: "hello",
          created_at: "2026-12-06T00:00:00Z",
        },
        assistant_message: {
          id: "assistant-message",
          role: "assistant",
          content: "hi",
          created_at: "2026-12-06T00:00:01Z",
        },
      }))
      .mockResolvedValueOnce(jsonResponse(200, []))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const token = makeToken(Math.floor(Date.now() / 1000) + 900);
    const client = makeClient({ token });

    await client.sendMessage(conversationId, "hello");
    await client.getMessages(conversationId);
    await client.endSession();

    expect(fetchMock.mock.calls.map(([url, init]) => [url, init?.method])).toEqual([
      ["https://api.example.test/api/v1/conversations/00000000-0000-0000-0000-000000000002/messages", "POST"],
      ["https://api.example.test/api/v1/conversations/00000000-0000-0000-0000-000000000002/messages", "GET"],
      ["https://api.example.test/api/v1/auth/session", "DELETE"],
    ]);
    for (const [, init] of fetchMock.mock.calls) {
      expect(new Headers(init?.headers).get("Authorization")).toBe(`Bearer ${token}`);
    }
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({
      content: "hello", request_id: expect.stringMatching(/^[\da-f-]{36}$/),
    });
  });
});

describe("ApiClient token renewal", () => {
  it("refreshes a still-valid token before a request when it is near expiry", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-06T12:00:00Z"));
    const oldToken = makeToken(Math.floor(Date.now() / 1000) + 30);
    const renewedToken = makeToken(Math.floor(Date.now() / 1000) + 900);
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(200, {
        session_token: renewedToken,
        token_type: "bearer",
        expires_in: 900,
        bot_id: botId,
      }))
      .mockResolvedValueOnce(jsonResponse(201, conversationResponse()));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: oldToken });

    await client.createConversation();

    expect(fetchMock.mock.calls[0]?.[0]).toBe(
      "https://api.example.test/api/v1/auth/session_token/refresh",
    );
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${oldToken}`);
    expect(new Headers(fetchMock.mock.calls[1]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${renewedToken}`);
  });

  it("uses the host token provider after an authenticated token expires", async () => {
    const expiredToken = makeToken(Math.floor(Date.now() / 1000) - 1);
    const replacementToken = makeToken(Math.floor(Date.now() / 1000) + 900, "authenticated", conversationId);
    const tokenProvider = vi.fn().mockResolvedValue(replacementToken);
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(200, {
        user_message: {
          id: "user-message",
          role: "user",
          content: "hello",
          created_at: "2026-12-06T00:00:00Z",
        },
        assistant_message: {
          id: "assistant-message",
          role: "assistant",
          content: "hi",
          created_at: "2026-12-06T00:00:01Z",
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: expiredToken, token_provider: tokenProvider });

    await client.sendMessage(conversationId, "hello");

    expect(tokenProvider).toHaveBeenCalledWith({
      bot_id: botId,
      conversation_id: conversationId,
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${replacementToken}`);
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({
      content: "hello", request_id: expect.stringMatching(/^[\da-f-]{36}$/),
    });
  });

  it("does not pass a previous conversation when creating a new one", async () => {
    const tokenProvider = vi.fn().mockResolvedValue(
      makeToken(Math.floor(Date.now() / 1000) + 900),
    );
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(201, conversationResponse()),
    );
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({
      token: makeToken(Math.floor(Date.now() / 1000) - 1),
      conversation_id: conversationId,
      token_provider: tokenProvider,
    });

    await client.createConversation();

    expect(tokenProvider).toHaveBeenCalledWith({ bot_id: botId });
  });

  it("does not revive an expired anonymous session through the host provider", async () => {
    const tokenProvider = vi.fn().mockResolvedValue("replacement-token");
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({
      token: makeToken(Math.floor(Date.now() / 1000) - 1, "anonymous"),
      token_provider: tokenProvider,
    });

    await expect(client.getMessages(conversationId)).rejects.toMatchObject({
      code: "UNAUTHORIZED",
      status: 401,
    });
    expect(tokenProvider).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not renew or call the token provider when ending a session", async () => {
    const tokenProvider = vi.fn().mockResolvedValue("replacement-token");
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const token = makeToken(Math.floor(Date.now() / 1000) - 1);
    const client = makeClient({ token, token_provider: tokenProvider });

    await client.endSession();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("https://api.example.test/api/v1/auth/session");
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${token}`);
    expect(tokenProvider).not.toHaveBeenCalled();
  });

  it("replaces an authenticated token and retries once on an early TOKEN_EXPIRED response", async () => {
    const oldToken = makeToken(Math.floor(Date.now() / 1000) + 900);
    const newToken = makeToken(Math.floor(Date.now() / 1000) + 1200);
    const tokenProvider = vi.fn().mockResolvedValue(newToken);
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(401, {
        error: { code: "TOKEN_EXPIRED", message: "Authentication is required." },
      }))
      .mockResolvedValueOnce(jsonResponse(201, conversationResponse()));
    vi.stubGlobal("fetch", fetchMock);

    await makeClient({ token: oldToken, token_provider: tokenProvider }).createConversation();

    expect(tokenProvider).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${oldToken}`);
    expect(new Headers(fetchMock.mock.calls[1]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${newToken}`);
    expect(fetchMock.mock.calls[1]?.[1]?.body).toBe("{}");
  });

  it("never retries a revoked or generically unauthorized session", async () => {
    const tokenProvider = vi.fn().mockResolvedValue(makeToken(Math.floor(Date.now() / 1000) + 1200));
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(401, { error: { code: "SESSION_INACTIVE" } }))
      .mockResolvedValueOnce(jsonResponse(401, { error: { code: "UNAUTHORIZED" } }));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token_provider: tokenProvider });

    await expect(client.getMessages(conversationId)).rejects.toMatchObject({
      code: "SESSION_INACTIVE",
    });
    await expect(client.getMessages(conversationId)).rejects.toMatchObject({
      code: "UNAUTHORIZED",
    });
    expect(tokenProvider).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("replaces an authenticated token missing exp before making a request", async () => {
    const tokenProvider = vi.fn().mockResolvedValue(makeToken(Math.floor(Date.now() / 1000) + 900));
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () =>
      jsonResponse(201, conversationResponse()),
    );
    vi.stubGlobal("fetch", fetchMock);

    for (const claims of [
      { session_kind: "authenticated" },
      { session_kind: "authenticated", exp: "not-a-number" },
    ]) {
      await makeClient({
        token: makeTokenWithClaims(claims),
        token_provider: tokenProvider,
      }).createConversation();
    }

    expect(tokenProvider).toHaveBeenCalledTimes(2);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("rejects a malformed replacement token before retrying", async () => {
    const tokenProvider = vi.fn().mockResolvedValue("not-a-jwt");
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(401, { error: { code: "TOKEN_EXPIRED" } }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(makeClient({ token_provider: tokenProvider }).createConversation())
      .rejects.toMatchObject({ code: "UNAUTHORIZED" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("shares one host-token replacement across concurrent expired requests", async () => {
    const oldToken = makeToken(Math.floor(Date.now() / 1000) + 900);
    const newToken = makeToken(Math.floor(Date.now() / 1000) + 1200, "authenticated", conversationId);
    const tokenProvider = vi.fn().mockResolvedValue(newToken);
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async (_url, init) => {
      const bearer = new Headers(init?.headers).get("Authorization");
      return bearer === `Bearer ${oldToken}`
        ? jsonResponse(401, { error: { code: "TOKEN_EXPIRED" } })
        : jsonResponse(200, []);
    });
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: oldToken, token_provider: tokenProvider });

    const results = await Promise.all([
      client.getMessages(conversationId),
      client.getMessages(conversationId),
    ]);

    expect(results).toEqual([[], []]);
    expect(tokenProvider).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(4);
  });

  it("reuses the same message request ID when retrying after token expiry", async () => {
    const newToken = makeToken(Math.floor(Date.now() / 1000) + 1200, "authenticated", conversationId);
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(401, { error: { code: "TOKEN_EXPIRED" } }))
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token_provider: async () => newToken });

    await client.sendMessage(conversationId, "hello");

    const [first, second] = fetchMock.mock.calls.map(([, request]) => request?.body);
    expect(first).toBe(second);
    expect(JSON.parse(String(first)).request_id).toMatch(/^[\da-f-]{36}$/);
  });

  it.each(["resolves", "rejects", "stays pending"])("times out a shared host callback that %s", async (outcome) => {
    vi.useFakeTimers();
    const nowSeconds = Math.floor(Date.now() / 1000);
    const oldToken = makeToken(nowSeconds - 1);
    const lateToken = makeToken(nowSeconds + 1200);
    const nextToken = makeToken(nowSeconds + 900);
    let resolveLate!: (token: string) => void;
    let rejectLate!: (error: Error) => void;
    const pending = new Promise<string>((resolve, reject) => {
      resolveLate = resolve;
      rejectLate = reject;
    });
    const tokenProvider = vi.fn().mockReturnValueOnce(pending).mockResolvedValueOnce(nextToken);
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () => jsonResponse(201, conversationResponse()));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: oldToken, token_provider: tokenProvider, request_timeout_ms: 25 });

    const requests = Promise.allSettled([client.createConversation(), client.createConversation()]);
    await vi.advanceTimersByTimeAsync(25);
    for (const result of await requests) {
      expect(result).toMatchObject({
        status: "rejected", reason: { code: "NETWORK_ERROR", message: "The host token provider timed out." },
      });
    }
    expect(tokenProvider).toHaveBeenCalledTimes(1);
    expect(fetchMock).not.toHaveBeenCalled();

    await client.createConversation();
    if (outcome === "resolves") {
      resolveLate(lateToken);
    } else if (outcome === "rejects") {
      rejectLate(new Error("late rejection"));
    }
    await vi.advanceTimersByTimeAsync(0);
    await client.createConversation();
    expect(tokenProvider).toHaveBeenCalledTimes(2);
    expect(new Headers(fetchMock.mock.calls[1]?.[1]?.headers).get("Authorization")).toBe(`Bearer ${nextToken}`);
  });

  it("fails closed for an anonymous or undecodable token missing exp", async () => {
    const tokenProvider = vi.fn().mockResolvedValue(makeToken(Math.floor(Date.now() / 1000) + 900));
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);

    for (const token of [makeTokenWithClaims({ session_kind: "anonymous" }), "not-a-jwt"]) {
      await expect(makeClient({ token, token_provider: tokenProvider }).createConversation())
        .rejects.toMatchObject({ code: "UNAUTHORIZED", status: 401 });
    }
    expect(tokenProvider).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("uses the host provider if refresh gets TOKEN_EXPIRED before local exp", async () => {
    const oldToken = makeToken(Math.floor(Date.now() / 1000) + 30);
    const newToken = makeToken(Math.floor(Date.now() / 1000) + 900);
    const tokenProvider = vi.fn().mockResolvedValue(newToken);
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(401, { error: { code: "TOKEN_EXPIRED" } }))
      .mockResolvedValueOnce(jsonResponse(201, conversationResponse()));
    vi.stubGlobal("fetch", fetchMock);

    await makeClient({ token: oldToken, token_provider: tokenProvider }).createConversation();

    expect(tokenProvider).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("https://api.example.test/api/v1/auth/session_token/refresh");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("limits expired-token recovery to one request retry", async () => {
    const tokenProvider = vi.fn().mockResolvedValue(makeToken(Math.floor(Date.now() / 1000) + 1200));
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () =>
      jsonResponse(401, { error: { code: "TOKEN_EXPIRED" } }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(makeClient({ token_provider: tokenProvider }).createConversation())
      .rejects.toMatchObject({ code: "TOKEN_EXPIRED" });
    expect(tokenProvider).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not store conversation_id state and keeps valid tokens intact when requests fail", async () => {
    const missingId = "00000000-0000-0000-0000-000000000999";
    const validToken = makeToken(Math.floor(Date.now() / 1000) + 900);
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(429, { error: { code: "RATE_LIMITED" } }))
      .mockResolvedValueOnce(jsonResponse(404, { error: { code: "CONVERSATION_NOT_FOUND" } }))
      .mockResolvedValueOnce(jsonResponse(201, conversationResponse()));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: validToken, conversation_id: conversationId });

    expect("conversationId" in client).toBe(false);
    await expect(client.createConversation()).rejects.toMatchObject({ code: "RATE_LIMITED" });
    await expect(client.getMessages(missingId)).rejects.toMatchObject({
      code: "CONVERSATION_NOT_FOUND",
    });
    await expect(client.createConversation()).resolves.toMatchObject({
      conversation_id: conversationId,
    });
    expect(new Headers(fetchMock.mock.calls[2]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${validToken}`);
  });

  it("isolates concurrent getMessages and createConversation on an expired token", async () => {
    const nowSeconds = Math.floor(Date.now() / 1000);
    const expiredToken = makeToken(nowSeconds - 1);
    const scopedToken = makeToken(nowSeconds + 900, "authenticated", conversationId);
    const unboundToken = makeToken(nowSeconds + 900, "authenticated");
    const tokenProvider = vi.fn(async (context: { conversation_id?: string }) => (
      context.conversation_id ? scopedToken : unboundToken
    ));
    const fetchMock = vi.fn<typeof fetch>(async (url) => (
      String(url).endsWith("/conversations")
        ? jsonResponse(201, conversationResponse())
        : jsonResponse(200, [])
    ));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: expiredToken, token_provider: tokenProvider });

    const [messages, created] = await Promise.all([
      client.getMessages(conversationId),
      client.createConversation(),
    ]);

    expect(messages).toEqual([]);
    expect(created.conversation_id).toBe(conversationId);
    expect(tokenProvider).toHaveBeenCalledTimes(2);
    expect(tokenProvider.mock.calls.map(([ctx]) => ctx)).toEqual([
      { bot_id: botId, conversation_id: conversationId },
      { bot_id: botId },
    ]);
    const historyCall = fetchMock.mock.calls.find(([url]) => String(url).includes("/messages"));
    const createCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/conversations"));
    expect(new Headers(historyCall?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${scopedToken}`);
    expect(new Headers(createCall?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${unboundToken}`);
  });

  it("isolates concurrent expired requests targeting distinct conversations", async () => {
    const otherConversationId = "00000000-0000-0000-0000-000000000003";
    const nowSeconds = Math.floor(Date.now() / 1000);
    const tokenA = makeToken(nowSeconds + 900, "authenticated", conversationId);
    const tokenB = makeToken(nowSeconds + 900, "authenticated", otherConversationId);
    const tokenProvider = vi.fn(async (context: { conversation_id?: string }) => (
      context.conversation_id === conversationId ? tokenA : tokenB
    ));
    const fetchMock = vi.fn<typeof fetch>(async () => jsonResponse(200, []));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: makeToken(nowSeconds - 1), token_provider: tokenProvider });

    await Promise.all([
      client.getMessages(conversationId),
      client.getMessages(otherConversationId),
    ]);

    expect(tokenProvider).toHaveBeenCalledTimes(2);
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${tokenA}`);
    expect(new Headers(fetchMock.mock.calls[1]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${tokenB}`);
  });

  it("does not coalesce renewAuthenticatedSession onto an in-flight unbound refresh", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-06T12:00:00Z"));
    const nowSeconds = Math.floor(Date.now() / 1000);
    const nearExpiryToken = makeToken(nowSeconds + 30);
    const refreshedUnbound = makeToken(nowSeconds + 900);
    const renewedScoped = makeToken(nowSeconds + 1200, "authenticated", conversationId);

    let resolveRefresh!: (response: Response) => void;
    const pendingRefresh = new Promise<Response>((resolve) => {
      resolveRefresh = resolve;
    });
    const tokenProvider = vi.fn().mockResolvedValue(renewedScoped);
    const fetchMock = vi.fn<typeof fetch>()
      .mockReturnValueOnce(pendingRefresh)
      .mockResolvedValueOnce(jsonResponse(201, conversationResponse()));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: nearExpiryToken, token_provider: tokenProvider });

    const createPromise = client.createConversation();
    const renewPromise = client.renewAuthenticatedSession(conversationId);
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(tokenProvider).not.toHaveBeenCalled();

    resolveRefresh(jsonResponse(200, {
      session_token: refreshedUnbound,
      token_type: "bearer",
      expires_in: 900,
      bot_id: botId,
    }));

    await Promise.all([createPromise, renewPromise]);

    expect(tokenProvider).toHaveBeenCalledTimes(1);
    expect(tokenProvider).toHaveBeenCalledWith({
      bot_id: botId,
      conversation_id: conversationId,
    });
    expect(new Headers(fetchMock.mock.calls[1]?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${refreshedUnbound}`);
    expect((client as unknown as { token: string }).token).toBe(renewedScoped);
  });

  it("isolates concurrent 401 TOKEN_EXPIRED retries across different conversation scopes", async () => {
    const nowSeconds = Math.floor(Date.now() / 1000);
    const oldToken = makeToken(nowSeconds + 900);
    const scopedToken = makeToken(nowSeconds + 1200, "authenticated", conversationId);
    const unboundToken = makeToken(nowSeconds + 1200, "authenticated");
    const tokenProvider = vi.fn(async (context: { conversation_id?: string }) => (
      context.conversation_id ? scopedToken : unboundToken
    ));
    const fetchMock = vi.fn<typeof fetch>(async (url, init) => {
      const auth = new Headers(init?.headers).get("Authorization");
      if (auth === `Bearer ${oldToken}`) {
        return jsonResponse(401, { error: { code: "TOKEN_EXPIRED" } });
      }
      return String(url).endsWith("/conversations")
        ? jsonResponse(201, conversationResponse())
        : jsonResponse(200, []);
    });
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ token: oldToken, token_provider: tokenProvider });

    const [messages, created] = await Promise.all([
      client.getMessages(conversationId),
      client.createConversation(),
    ]);

    expect(messages).toEqual([]);
    expect(created.conversation_id).toBe(conversationId);
    expect(tokenProvider).toHaveBeenCalledTimes(2);
    const retryCalls = fetchMock.mock.calls.filter(
      ([, init]) => new Headers(init?.headers).get("Authorization") !== `Bearer ${oldToken}`,
    );
    const retryHistory = retryCalls.find(([url]) => String(url).includes("/messages"));
    const retryCreate = retryCalls.find(([url]) => String(url).endsWith("/conversations"));
    expect(new Headers(retryHistory?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${scopedToken}`);
    expect(new Headers(retryCreate?.[1]?.headers).get("Authorization"))
      .toBe(`Bearer ${unboundToken}`);
  });
});

describe("ApiClient errors and timeout", () => {
  it("prefers a recognized backend error code and falls back to HTTP status", async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(502, {
        error: { code: "AI_PROVIDER_ERROR", message: "The provider failed." },
      }))
      .mockResolvedValueOnce(jsonResponse(429, {
        error: { code: "UNRECOGNIZED_CODE", message: "Try again." },
      }));
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient();

    await expect(client.createConversation()).rejects.toMatchObject({
      code: "AI_PROVIDER_ERROR",
      status: 502,
      message: "The provider failed.",
    });
    await expect(client.createConversation()).rejects.toMatchObject({
      code: "RATE_LIMITED",
      status: 429,
      message: "Try again.",
    });
  });

  it("aborts requests at the configured timeout", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn(
      (_input: RequestInfo | URL, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener(
            "abort",
            () => reject(new DOMException("Aborted", "AbortError")),
            { once: true },
          );
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ request_timeout_ms: 25 });

    const request = client.createConversation();
    const rejection = expect(request).rejects.toMatchObject({
      code: "NETWORK_ERROR",
      message: "The request timed out.",
    });
    await vi.advanceTimersByTimeAsync(25);
    await rejection;
  });

  it.each([
    { label: "empty endpoint", overrides: { endpoint: "" } },
    { label: "whitespace endpoint", overrides: { endpoint: "   " } },
    { label: "empty bot_id", overrides: { bot_id: "" } },
    { label: "whitespace bot_id", overrides: { bot_id: "   " } },
    { label: "empty token", overrides: { token: "" } },
    { label: "whitespace token", overrides: { token: "   " } },
  ])("rejects $label in constructor with INVALID_REQUEST", ({ overrides }) => {
    let caught: unknown;
    try {
      makeClient(overrides);
    } catch (error) {
      caught = error;
    }
    expect(caught).toMatchObject({
      name: "ChatbotError",
      code: "INVALID_REQUEST",
    });
  });

  it("trims bot_id and token in constructor before sending requests", async () => {
    const rawToken = makeToken(Math.floor(Date.now() / 1000) + 900);
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(201, conversationResponse()),
    );
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient({ bot_id: `  ${botId}  `, token: `  ${rawToken}  ` });

    await client.createConversation();

    const [, init] = fetchMock.mock.calls[0] ?? [];
    expect(new Headers(init?.headers).get("Authorization")).toBe(`Bearer ${rawToken}`);
  });
});
