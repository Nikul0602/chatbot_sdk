import type {
  ChatbotError,
  ChatbotErrorCode,
  ChatbotOptions,
  Message,
  SessionTokenProviderContext,
} from "./types";

const API_PREFIX = "/api/v1";
const DEFAULT_TIMEOUT_MS = 30_000;
const TOKEN_REFRESH_BUFFER_MS = 60_000;

export interface ConversationResponse {
  conversation_id: string;
  bot_id: string;
  created_at: string;
}

export interface SendMessageResponse {
  user_message: Message;
  assistant_message: Message;
}

interface SessionTokenResponse {
  session_token: string;
  token_type: "bearer";
  expires_in: number;
  bot_id: string;
}

export interface TokenClaims {
  exp?: unknown;
  session_kind?: unknown;
  bot_id?: unknown;
  user_id?: unknown;
  external_user_id?: unknown;
  conversation_id?: unknown;
}

interface ErrorPayload {
  error?: {
    code?: unknown;
    message?: unknown;
  };
}

const CHATBOT_ERROR_CODES = new Set<ChatbotErrorCode>([
  "NETWORK_ERROR",
  "INVALID_MESSAGE",
  "INVALID_REQUEST",
  "UNAUTHORIZED",
  "TOKEN_EXPIRED",
  "SESSION_INACTIVE",
  "FORBIDDEN",
  "CONVERSATION_NOT_FOUND",
  "MESSAGE_IN_PROGRESS",
  "IDEMPOTENCY_CONFLICT",
  "RATE_LIMITED",
  "AI_PROVIDER_ERROR",
  "SERVER_ERROR",
]);

class ApiClientError extends Error implements ChatbotError {
  readonly code: ChatbotErrorCode;
  readonly status?: number;

  constructor(code: ChatbotErrorCode, message: string, status?: number) {
    super(message);
    this.name = "ChatbotError";
    this.code = code;
    this.status = status;
  }
}

type TokenUpdateKind = "refresh" | "replace";

interface TokenUpdateTask {
  kind: TokenUpdateKind;
  targetConversationId: string | undefined;
  promise: Promise<string>;
}

/** Send typed requests to the chatbot API using a short-lived SDK token. */
export class ApiClient {
  private readonly apiBaseUrl: string;
  private readonly botId: string;
  private readonly requestTimeoutMs: number;
  private readonly tokenProvider: ChatbotOptions["token_provider"];
  private token: string;
  private tokenUpdate: TokenUpdateTask | null = null;

  constructor(options: ChatbotOptions, private readonly lifetime?: AbortSignal) {
    const endpoint = typeof options.endpoint === "string"
      ? options.endpoint.trim().replace(/\/+$/, "")
      : "";
    if (!endpoint) {
      throw new ApiClientError("INVALID_REQUEST", "An API endpoint is required.");
    }
    const botId = typeof options.bot_id === "string" ? options.bot_id.trim() : "";
    if (!botId) {
      throw new ApiClientError("INVALID_REQUEST", "A bot ID is required.");
    }
    const token = typeof options.token === "string" ? options.token.trim() : "";
    if (!token) {
      throw new ApiClientError("INVALID_REQUEST", "An SDK session token is required.");
    }

    const timeout = options.request_timeout_ms ?? DEFAULT_TIMEOUT_MS;
    if (!Number.isFinite(timeout) || timeout <= 0) {
      throw new ApiClientError(
        "INVALID_REQUEST",
        "The request timeout must be a positive number of milliseconds.",
      );
    }

    this.apiBaseUrl = endpoint.endsWith(API_PREFIX)
      ? endpoint
      : `${endpoint}${API_PREFIX}`;
    this.botId = botId;
    this.token = token;
    this.tokenProvider = options.token_provider;
    this.requestTimeoutMs = timeout;
  }

  /** Create a conversation using the bot identity verified by the SDK token. */
  async createConversation(): Promise<ConversationResponse> {
    return this.authorizedRequest<ConversationResponse>(
      "POST",
      "/conversations",
      {},
      undefined,
    );
  }

  /** Persist a user message and return the resulting user/assistant pair. */
  async sendMessage(
    conversationId: string,
    content: string,
    requestId = createMessageRequestId(),
  ): Promise<SendMessageResponse> {
    return this.authorizedRequest<SendMessageResponse>(
      "POST",
      `/conversations/${encodeURIComponent(conversationId)}/messages`,
      { content, request_id: requestId },
      conversationId,
    );
  }

  /** Read a chronological page. Use its first message ID as before for older messages. */
  async getMessages(
    conversationId: string,
    page: { limit?: number; before?: string } = {},
  ): Promise<Message[]> {
    const params = new URLSearchParams();
    if (page.limit !== undefined) params.set("limit", String(page.limit));
    if (page.before !== undefined) params.set("before", page.before);
    const query = params.toString();
    return this.authorizedRequest<Message[]>(
      "GET",
      `/conversations/${encodeURIComponent(conversationId)}/messages${query ? "?" + query : ""}`,
      undefined,
      conversationId,
    );
  }

  /** End the current SDK session without requesting a replacement token. */
  async endSession(): Promise<void> {
    await this.request<void>("DELETE", "/auth/session", this.token);
  }

  get sessionExpiresAt(): number | null {
    return tokenExpiryMilliseconds(decodeTokenClaims(this.token));
  }

  /** Obtain a fresh host token for authenticated initialization or a new chat. */
  async renewAuthenticatedSession(conversationId?: string): Promise<void> {
    const claims = decodeTokenClaims(this.token);
    if (claims?.session_kind !== "authenticated") {
      throw new ApiClientError("UNAUTHORIZED", "An authenticated SDK session is required.", 401);
    }
    const token = await this.replaceAuthenticatedToken(this.token, claims, conversationId, true);
    if ((decodeTokenClaims(token)?.conversation_id ?? undefined) !== conversationId) {
      throw new ApiClientError("UNAUTHORIZED", "The host returned a token for a different session scope.", 401);
    }
  }

  private async authorizedRequest<T>(
    method: string,
    path: string,
    body: unknown,
    targetConversationId: string | undefined,
  ): Promise<T> {
    const token = await this.ensureFreshToken(targetConversationId);
    try {
      return await this.request<T>(method, path, token, body);
    } catch (error) {
      if (
        !isChatbotError(error)
        || error.status !== 401
        || error.code !== "TOKEN_EXPIRED"
      ) {
        throw error;
      }
      const claims = decodeTokenClaims(token);
      if (claims?.session_kind !== "authenticated") {
        throw error;
      }
      const replacementToken = await this.replaceAuthenticatedToken(
        token,
        claims,
        targetConversationId,
      );
      return this.request<T>(method, path, replacementToken, body);
    }
  }

  private async ensureFreshToken(targetConversationId: string | undefined): Promise<string> {
    while (true) {
      const currentToken = this.token;
      const claims = decodeTokenClaims(currentToken);
      const kind = resolveTokenUpdateKind(
        claims,
        tokenExpiryMilliseconds(claims),
        targetConversationId,
        this.tokenProvider !== undefined,
      );
      if (kind === null) {
        return currentToken;
      }
      if (this.tokenUpdate) {
        if (
          this.tokenUpdate.kind === kind
          && this.tokenUpdate.targetConversationId === targetConversationId
        ) {
          return this.tokenUpdate.promise;
        }
        await this.tokenUpdate.promise.catch(() => undefined);
        continue;
      }
      return this.startTokenUpdate(kind, targetConversationId, () => (
        kind === "replace"
          ? this.obtainReplacementToken(claims, targetConversationId)
          : this.refreshCurrentToken(currentToken, claims, targetConversationId)
      ));
    }
  }

  private async refreshCurrentToken(
    currentToken: string,
    claims: TokenClaims | null,
    targetConversationId: string | undefined,
  ): Promise<string> {
    try {
      const response = await this.request<SessionTokenResponse>(
        "POST",
        "/auth/session_token/refresh",
        currentToken,
      );
      return this.acceptUpdatedToken(response.session_token);
    } catch (error) {
      if (
        isChatbotError(error)
        && error.status === 401
        && error.code === "TOKEN_EXPIRED"
        && claims?.session_kind === "authenticated"
      ) {
        return this.obtainReplacementToken(claims, targetConversationId);
      }
      throw error;
    }
  }

  private async replaceAuthenticatedToken(
    failedToken: string,
    claims: TokenClaims,
    targetConversationId: string | undefined,
    force = false,
  ): Promise<string> {
    while (true) {
      const activeUpdate = this.tokenUpdate;
      if (activeUpdate) {
        if (
          activeUpdate.kind === "replace"
          && activeUpdate.targetConversationId === targetConversationId
        ) {
          return activeUpdate.promise;
        }
        await activeUpdate.promise.catch(() => undefined);
        continue;
      }

      if (!force && this.token !== failedToken) {
        const updatedToken = this.token;
        const updatedClaims = decodeTokenClaims(updatedToken);
        const updatedExpiry = tokenExpiryMilliseconds(updatedClaims);
        if (
          updatedExpiry !== null
          && updatedExpiry > Date.now()
          && tokenScopeMatches(updatedClaims, targetConversationId)
        ) {
          return updatedToken;
        }
        if (updatedClaims) {
          claims = updatedClaims;
        }
      }

      return this.startTokenUpdate("replace", targetConversationId, () =>
        this.obtainReplacementToken(claims, targetConversationId),
      );
    }
  }

  private startTokenUpdate(
    kind: TokenUpdateKind,
    targetConversationId: string | undefined,
    runner: () => Promise<string>,
  ): Promise<string> {
    const update: TokenUpdateTask = {
      kind,
      targetConversationId,
      promise: Promise.resolve(""),
    };
    this.tokenUpdate = update;
    update.promise = runner().finally(() => {
      if (this.tokenUpdate === update) {
        this.tokenUpdate = null;
      }
    });
    return update.promise;
  }

  private async obtainReplacementToken(
    claims: TokenClaims | null,
    targetConversationId: string | undefined,
  ): Promise<string> {
    if (claims?.session_kind !== "authenticated") {
      throw new ApiClientError(
        "UNAUTHORIZED",
        "The anonymous SDK session expired and cannot be resumed.",
        401,
      );
    }
    const provider = this.tokenProvider;
    if (!provider) {
      throw new ApiClientError(
        "UNAUTHORIZED",
        "The SDK session expired and no token provider is configured.",
        401,
      );
    }

    if (this.lifetime?.aborted) {
      throw new ApiClientError("INVALID_REQUEST", "The chatbot has been destroyed.");
    }
    const context: SessionTokenProviderContext = {
      bot_id: this.botId,
      ...(targetConversationId ? { conversation_id: targetConversationId } : {}),
    };
    let timeout: ReturnType<typeof setTimeout> | undefined;
    let onAbort: (() => void) | undefined;
    let replacementToken: string;
    try {
      const deadline = new Promise<never>((_resolve, reject) => {
        timeout = globalThis.setTimeout(() => {
          reject(new ApiClientError("NETWORK_ERROR", "The host token provider timed out."));
        }, this.requestTimeoutMs);
        if (this.lifetime) {
          onAbort = () => reject(new ApiClientError("INVALID_REQUEST", "The chatbot has been destroyed."));
          this.lifetime.addEventListener("abort", onAbort, { once: true });
        }
      });
      replacementToken = await Promise.race([deadline, provider(context)]);
    } catch (error) {
      if (this.lifetime?.aborted) {
        throw new ApiClientError("INVALID_REQUEST", "The chatbot has been destroyed.");
      }
      if (isChatbotError(error)) {
        throw error;
      }
      throw new ApiClientError(
        "NETWORK_ERROR",
        "The host could not provide a renewed SDK token.",
      );
    } finally {
      globalThis.clearTimeout(timeout);
      if (onAbort) {
        this.lifetime?.removeEventListener("abort", onAbort);
      }
    }

    const normalizedReplacement = typeof replacementToken === "string"
      ? replacementToken.trim()
      : "";
    const replacementClaims = decodeTokenClaims(normalizedReplacement);
    const replacementExpiry = tokenExpiryMilliseconds(replacementClaims);
    if (
      !normalizedReplacement
      || normalizedReplacement === this.token
      || replacementClaims?.session_kind !== "authenticated"
      || replacementExpiry === null
      || replacementExpiry <= Date.now()
    ) {
      throw new ApiClientError(
        "UNAUTHORIZED",
        "The host did not provide a fresh SDK token.",
        401,
      );
    }
    if ((replacementClaims.conversation_id ?? undefined) !== targetConversationId) {
      throw new ApiClientError("UNAUTHORIZED", "The host returned a token for a different session scope.", 401);
    }
    this.token = normalizedReplacement;
    return normalizedReplacement;
  }

  private acceptUpdatedToken(token: string): string {
    if (!token.trim()) {
      throw new ApiClientError(
        "SERVER_ERROR",
        "The server returned an invalid session token.",
      );
    }
    this.token = token;
    return token;
  }

  private async request<T>(
    method: string,
    path: string,
    token: string,
    body?: unknown,
  ): Promise<T> {
    const controller = new AbortController();
    const timeout = globalThis.setTimeout(
      () => controller.abort(),
      this.requestTimeoutMs,
    );
    const headers = new Headers({ Authorization: `Bearer ${token}` });
    const signal = this.lifetime
      ? AbortSignal.any([this.lifetime, controller.signal])
      : controller.signal;
    const init: RequestInit = { method, headers, signal };
    if (body !== undefined) {
      headers.set("Content-Type", "application/json");
      init.body = JSON.stringify(body);
    }

    try {
      let response: Response;
      try {
        response = await fetch(`${this.apiBaseUrl}${path}`, init);
      } catch (error) {
        throw networkError(error);
      }

      if (!response.ok) {
        let payload: unknown;
        try {
          payload = await response.json();
        } catch {
          payload = null;
        }
        throw normalizeHttpError(response.status, payload);
      }

      if (response.status === 204) {
        return undefined as T;
      }
      try {
        return await response.json() as T;
      } catch (error) {
        if (isAbortError(error)) {
          throw networkError(error);
        }
        throw new ApiClientError(
          "SERVER_ERROR",
          "The server returned an invalid response.",
          response.status,
        );
      }
    } catch (error) {
      if (this.lifetime?.aborted) {
        throw new ApiClientError("INVALID_REQUEST", "The chatbot has been destroyed.");
      }
      throw error;
    } finally {
      globalThis.clearTimeout(timeout);
    }
  }
}

export function createMessageRequestId(): string {
  // getRandomValues is also available to SDK consumers on HTTP origins.
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6]! & 0x0f) | 0x40;
  bytes[8] = (bytes[8]! & 0x3f) | 0x80;
  const hex = Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** Decode local hints only; token signatures and authorization belong to the backend. */
export function decodeTokenClaims(token: string): TokenClaims | null {
  const payloadSegment = token.split(".")[1];
  if (!payloadSegment) {
    return null;
  }

  try {
    const base64 = payloadSegment.replace(/-/g, "+").replace(/_/g, "/");
    const paddedBase64 = base64.padEnd(Math.ceil(base64.length / 4) * 4, "=");
    const binary = atob(paddedBase64);
    const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
    const claims: unknown = JSON.parse(new TextDecoder().decode(bytes));
    if (typeof claims === "object" && claims !== null) {
      return claims as TokenClaims;
    }
  } catch {
    return null;
  }
  return null;
}

function tokenExpiryMilliseconds(claims: TokenClaims | null): number | null {
  return typeof claims?.exp === "number" && Number.isFinite(claims.exp)
    ? claims.exp * 1000
    : null;
}

function tokenConversationId(claims: TokenClaims | null): string | undefined {
  return typeof claims?.conversation_id === "string" && claims.conversation_id.length > 0
    ? claims.conversation_id
    : undefined;
}

function tokenScopeMatches(
  claims: TokenClaims | null,
  targetConversationId: string | undefined,
): boolean {
  const currentScope = tokenConversationId(claims);
  if (targetConversationId === undefined) {
    return currentScope === undefined;
  }
  return currentScope === undefined || currentScope === targetConversationId;
}

function resolveTokenUpdateKind(
  claims: TokenClaims | null,
  expiresAt: number | null,
  targetConversationId: string | undefined,
  hasTokenProvider: boolean,
): TokenUpdateKind | null {
  if (expiresAt === null) {
    if (claims?.session_kind !== "authenticated") {
      throw new ApiClientError("UNAUTHORIZED", "The SDK token is invalid.", 401);
    }
    return "replace";
  }

  const scopeCompatible = tokenScopeMatches(claims, targetConversationId);
  const expired = expiresAt <= Date.now();
  const nearExpiry = expiresAt - Date.now() <= TOKEN_REFRESH_BUFFER_MS;
  const needsScopeReplacement = !scopeCompatible
    && claims?.session_kind === "authenticated"
    && hasTokenProvider;
  if (!nearExpiry && !needsScopeReplacement) {
    return null;
  }
  return expired || needsScopeReplacement ? "replace" : "refresh";
}

function normalizeHttpError(status: number, payload: unknown): ApiClientError {
  const details = readErrorPayload(payload);
  const code = isChatbotErrorCode(details?.code)
    ? details.code
    : fallbackErrorCode(status);
  const message = typeof details?.message === "string" && details.message.length > 0
    ? details.message
    : `The request failed with status ${status}.`;
  return new ApiClientError(code, message, status);
}

function readErrorPayload(payload: unknown): ErrorPayload["error"] {
  if (typeof payload !== "object" || payload === null || !("error" in payload)) {
    return undefined;
  }
  const details = payload.error;
  if (typeof details !== "object" || details === null) {
    return undefined;
  }
  return details as ErrorPayload["error"];
}

function isChatbotErrorCode(value: unknown): value is ChatbotErrorCode {
  return typeof value === "string" && CHATBOT_ERROR_CODES.has(value as ChatbotErrorCode);
}

function fallbackErrorCode(status: number): ChatbotErrorCode {
  if (status === 401) {
    return "UNAUTHORIZED";
  }
  if (status === 403) {
    return "FORBIDDEN";
  }
  if (status === 404) {
    return "CONVERSATION_NOT_FOUND";
  }
  if (status === 408) {
    return "NETWORK_ERROR";
  }
  if (status === 429) {
    return "RATE_LIMITED";
  }
  if (status >= 500) {
    return "SERVER_ERROR";
  }
  return "INVALID_REQUEST";
}

function networkError(error: unknown): ApiClientError {
  return new ApiClientError(
    "NETWORK_ERROR",
    isAbortError(error) ? "The request timed out." : "The network request failed.",
  );
}

function isAbortError(error: unknown): boolean {
  return (
    typeof error === "object"
    && error !== null
    && "name" in error
    && error.name === "AbortError"
  );
}

function isChatbotError(error: unknown): error is ChatbotError {
  return (
    error instanceof Error
    && "code" in error
    && isChatbotErrorCode(error.code)
  );
}
