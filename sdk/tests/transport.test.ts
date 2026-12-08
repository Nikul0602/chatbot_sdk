import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiClient } from "../src/transport";

const botId = "00000000-0000-0000-0000-000000000001";
const conversationId = "00000000-0000-0000-0000-000000000002";

function makeToken(
  exp: number,
  sessionKind: "anonymous" | "authenticated" = "authenticated",
): string {
  const payload = btoa(JSON.stringify({ exp, session_kind: sessionKind }));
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
    expect(fetchMock.mock.calls[0]?.[1]?.body).toBe(JSON.stringify({ content: "hello" }));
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
    const replacementToken = makeToken(Math.floor(Date.now() / 1000) + 900);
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
    expect(fetchMock.mock.calls[0]?.[1]?.body).toBe(JSON.stringify({ content: "hello" }));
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
});
