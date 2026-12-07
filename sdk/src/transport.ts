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

interface TokenClaims {
  exp?: unknown;
  session_kind?: unknown;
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
  "FORBIDDEN",
  "CONVERSATION_NOT_FOUND",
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

/** Send typed requests to the chatbot API using a short-lived SDK token. */
export class ApiClient {
  private readonly apiBaseUrl: string;
  private readonly botId: string;
  private readonly requestTimeoutMs: number;
  private readonly tokenProvider: ChatbotOptions["token_provider"];
  private token: string;
  private conversationId: string | undefined;
  private tokenUpdate: Promise<void> | null = null;

  constructor(options: ChatbotOptions) {
    const endpoint = options.endpoint.trim().replace(/\/+$/, "");
    if (!endpoint) {
      throw new ApiClientError("INVALID_REQUEST", "An API endpoint is required.");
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
    this.botId = options.bot_id;
    this.token = options.token;
    this.conversationId = options.conversation_id;
    this.tokenProvider = options.token_provider;
    this.requestTimeoutMs = timeout;
  }

  /** Create a conversation using the bot identity verified by the SDK token. */
  async createConversation(): Promise<ConversationResponse> {
    this.conversationId = undefined;
    const response = await this.authorizedRequest<ConversationResponse>(
      "POST",
      "/conversations",
      {},
    );
    this.conversationId = response.conversation_id;
    return response;
  }

  /** Persist a user message and return the resulting user/assistant pair. */
  async sendMessage(
    conversationId: string,
    content: string,
  ): Promise<SendMessageResponse> {
    this.conversationId = conversationId;
    return this.authorizedRequest<SendMessageResponse>(
      "POST",
      `/conversations/${encodeURIComponent(conversationId)}/messages`,
      { content },
    );
  }

  /** Load the persisted messages for a conversation. */
  async getMessages(conversationId: string): Promise<Message[]> {
    this.conversationId = conversationId;
    return this.authorizedRequest<Message[]>(
      "GET",
      `/conversations/${encodeURIComponent(conversationId)}/messages`,
    );
  }

  /** End the current SDK session without requesting a replacement token. */
  async endSession(): Promise<void> {
    await this.request<void>("DELETE", "/auth/session", this.token);
  }

  private async authorizedRequest<T>(
    method: string,
    path: string,
    body?: unknown,
  ): Promise<T> {
    await this.ensureFreshToken();
    return this.request<T>(method, path, this.token, body);
  }

  private async ensureFreshToken(): Promise<void> {
    const claims = decodeTokenClaims(this.token);
    const expiresAt = tokenExpiryMilliseconds(claims);
    if (expiresAt === null || expiresAt - Date.now() > TOKEN_REFRESH_BUFFER_MS) {
      return;
    }

    if (this.tokenUpdate === null) {
      this.tokenUpdate = expiresAt <= Date.now()
        ? this.obtainReplacementToken(claims)
        : this.refreshCurrentToken(expiresAt, claims);
    }

    const update = this.tokenUpdate;
    try {
      await update;
    } finally {
      if (this.tokenUpdate === update) {
        this.tokenUpdate = null;
      }
    }
  }

  private async refreshCurrentToken(
    expiresAt: number,
    claims: TokenClaims | null,
  ): Promise<void> {
    try {
      const response = await this.request<SessionTokenResponse>(
        "POST",
        "/auth/session_token/refresh",
        this.token,
      );
      this.acceptUpdatedToken(response.session_token);
    } catch (error) {
      if (
        isChatbotError(error)
        && error.status === 401
        && expiresAt <= Date.now()
      ) {
        await this.obtainReplacementToken(claims);
        return;
      }
      throw error;
    }
  }

  private async obtainReplacementToken(claims: TokenClaims | null): Promise<void> {
    if (claims?.session_kind === "anonymous") {
      throw new ApiClientError(
        "UNAUTHORIZED",
        "The anonymous SDK session expired and cannot be resumed.",
        401,
      );
    }
    if (!this.tokenProvider) {
      throw new ApiClientError(
        "UNAUTHORIZED",
        "The SDK session expired and no token provider is configured.",
        401,
      );
    }

    const context: SessionTokenProviderContext = {
      bot_id: this.botId,
      ...(this.conversationId ? { conversation_id: this.conversationId } : {}),
    };
    let replacementToken: string;
    try {
      replacementToken = await this.tokenProvider(context);
    } catch (error) {
      if (isChatbotError(error)) {
        throw error;
      }
      throw new ApiClientError(
        "NETWORK_ERROR",
        "The host could not provide a renewed SDK token.",
      );
    }

    if (!replacementToken.trim() || replacementToken === this.token) {
      throw new ApiClientError(
        "UNAUTHORIZED",
        "The host did not provide a fresh SDK token.",
        401,
      );
    }
    this.token = replacementToken;
  }

  private acceptUpdatedToken(token: string): void {
    if (!token.trim()) {
      throw new ApiClientError(
        "SERVER_ERROR",
        "The server returned an invalid session token.",
      );
    }
    this.token = token;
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
    const init: RequestInit = { method, headers, signal: controller.signal };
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
    } finally {
      globalThis.clearTimeout(timeout);
    }
  }
}

function decodeTokenClaims(token: string): TokenClaims | null {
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
