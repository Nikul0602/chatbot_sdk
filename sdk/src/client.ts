import {
  isValidMessageContent,
  MAX_MESSAGE_LENGTH,
  registerClientBridge,
  unregisterClientBridge,
} from "./client_bridge";
import { ConversationStore } from "./conversation_store";
import { EventEmitter } from "./event_emitter";
import { ApiClient, decodeTokenClaims } from "./transport";
import type { SendMessageResponse } from "./transport";
import type { ChatbotError, ChatbotErrorCode, ChatbotEventMap, ChatbotOptions, Message } from "./types";

interface SessionHints {
  kind: "anonymous" | "authenticated";
  userId?: string;
  externalUserId?: string;
  conversationId?: string;
}

/** Headless conversation lifecycle. Decoded token hints never authorize access. */
export class Chatbot {
  private readonly api: ApiClient;
  private readonly store: ConversationStore;
  private readonly events = new EventEmitter();
  private readonly hints: SessionHints;
  private readonly busyListeners = new Set<(busy: boolean) => void>();
  private queue: Promise<void> = Promise.resolve();
  private endTask: Promise<void> | undefined;
  private expiryTimer: ReturnType<typeof setTimeout> | undefined;
  private generation = 0;
  private pendingOperations = 0;
  private initialized = false;
  private ended = false;
  private destroyed = false;

  constructor(options: ChatbotOptions) {
    const botId = options.bot_id.trim();
    this.hints = sessionHints(options.token, botId);
    const hints = this.hints;
    if (hints.conversationId && options.conversation_id && hints.conversationId !== options.conversation_id) {
      throw clientError("INVALID_REQUEST", "The conversation does not match the SDK token scope.");
    }
    const scope = { endpoint: options.endpoint, bot_id: botId };
    const conversation_id = options.conversation_id ?? hints.conversationId;
    this.store = hints.kind === "anonymous"
      ? new ConversationStore({ ...scope, session_kind: "anonymous" })
      : hints.userId !== undefined
        ? new ConversationStore({ ...scope, session_kind: "authenticated", user_id: hints.userId, conversation_id })
        : new ConversationStore({ ...scope, session_kind: "authenticated", external_user_id: hints.externalUserId!, conversation_id });
    const provider = options.token_provider;
    this.api = new ApiClient({
      ...options,
      bot_id: botId,
      token_provider: provider ? async (context) => {
        this.assertActive();
        const token = await provider(context);
        this.assertActive();
        const next = sessionHints(token, botId);
        if (
          next.kind !== "authenticated" || next.kind !== hints.kind
          || next.userId !== hints.userId || next.externalUserId !== hints.externalUserId
          || (next.conversationId !== undefined && next.conversationId !== context.conversation_id)
        ) {
          throw clientError("UNAUTHORIZED", "The host returned a token for a different session scope.", 401);
        }
        return token;
      } : undefined,
    });
    registerClientBridge(this, {
      uiOptions: {
        initially_open: options.initially_open,
        welcome_message: options.welcome_message,
        placeholder: options.placeholder,
        theme: options.theme ? { ...options.theme } : undefined,
      },
      isBusy: () => !this.destroyed && this.pendingOperations > 0,
      subscribe: ({ render, announce, onError, onBusyChange }) => {
        if (this.destroyed) {
          return () => {};
        }
        let subscribed = true;
        const unsubscribeState = this.store.subscribe(({ messages }) => {
          if (!subscribed) {
            return;
          }
          try {
            render(messages);
          } catch {
            // A rendering failure must not interrupt the conversation lifecycle.
          }
        });
        const unsubscribeReply = this.on("message", (message) => {
          if (subscribed && message.role === "assistant") {
            announce(message);
          }
        });
        const unsubscribeError = onError
          ? this.on("error", (error) => {
            if (subscribed) {
              onError(error);
            }
          })
          : () => {};
        const busyListener = (busy: boolean) => {
          if (subscribed) {
            try {
              onBusyChange?.(busy);
            } catch {
              // UI state observer failures must not break client operations.
            }
          }
        };
        if (onBusyChange) {
          this.busyListeners.add(busyListener);
        }
        return () => {
          subscribed = false;
          unsubscribeError();
          unsubscribeReply();
          unsubscribeState();
          this.busyListeners.delete(busyListener);
        };
      },
    });
  }

  get conversation_id(): string | undefined {
    return this.store.conversationId;
  }

  get messages(): Message[] {
    return this.store.messages;
  }

  on<K extends keyof ChatbotEventMap>(event: K, handler: (payload: ChatbotEventMap[K]) => void): () => void {
    if (this.destroyed) {
      throw clientError("INVALID_REQUEST", "The chatbot has been destroyed.");
    }
    return this.events.on(event, (payload) => {
      if (!this.destroyed) {
        try {
          handler(payload);
        } catch {
          // Subscriber failures must not turn a persisted message into a failed send.
        }
      }
    });
  }

  initialize(): Promise<void> {
    return this.run((generation) => this.initializeConversation(generation));
  }

  send_message(content: string): Promise<SendMessageResponse> {
    return this.run(async (generation) => {
      if (!isValidMessageContent(content)) {
        throw clientError("INVALID_MESSAGE", `Messages must contain between 1 and ${MAX_MESSAGE_LENGTH} characters.`);
      }
      await this.initializeConversation(generation);
      this.assertActive(generation);
      const response = await this.api.sendMessage(this.store.conversationId!, content);
      this.assertActive(generation);
      this.store.addMessages([response.user_message, response.assistant_message]);
      this.assertActive(generation);
      this.events.emit("message", { ...response.user_message });
      if (!this.ended && !this.destroyed) {
        this.events.emit("message", { ...response.assistant_message });
      }
      return response;
    });
  }

  clear_conversation(): Promise<void> {
    return this.run(async (generation) => {
      // A token bound to a saved conversation cannot create another one.
      if (this.hints.kind === "authenticated") {
        await this.api.renewAuthenticatedSession();
        this.assertActive(generation);
      }
      const conversation = await this.api.createConversation();
      this.assertActive(generation);
      this.store.setConversationId(conversation.conversation_id);
      this.store.loadHistory([]);
      this.initialized = true;
      this.events.emit("conversation_created", { conversation_id: conversation.conversation_id });
    });
  }

  end_session(): Promise<void> {
    if (this.destroyed) {
      return Promise.reject(clientError("INVALID_REQUEST", "The chatbot has been destroyed."));
    }
    if (this.endTask) {
      return this.endTask;
    }
    this.ended = true;
    this.generation++;
    this.initialized = false;
    this.clearExpiryTimer();
    this.store.clearSession({ preserveConversation: this.hints.kind === "authenticated" });
    this.endTask = this.api.endSession().catch((error: unknown) => {
      const failure = operationError(error);
      if (!this.destroyed) {
        this.events.emit("error", failure);
      }
      throw failure;
    });
    return this.endTask;
  }

  destroy(): void {
    if (this.destroyed) {
      return;
    }
    this.destroyed = true;
    this.ended = true;
    this.generation++;
    this.initialized = false;
    this.clearExpiryTimer();
    this.events.removeAllListeners();
    this.store.clearSession({ preserveConversation: this.hints.kind === "authenticated" });
    this.store.clearSubscribers();
    this.busyListeners.clear();
    this.pendingOperations = 0;
    unregisterClientBridge(this);
  }

  private async initializeConversation(generation: number): Promise<void> {
    if (this.initialized) {
      return;
    }
    if (this.hints.kind === "authenticated") {
      await this.api.renewAuthenticatedSession(this.store.conversationId);
      this.assertActive(generation);
    }
    if (!this.store.conversationId) {
      const conversation = await this.api.createConversation();
      this.assertActive(generation);
      this.store.setConversationId(conversation.conversation_id);
      this.events.emit("conversation_created", { conversation_id: conversation.conversation_id });
      this.assertActive(generation);
    }
    const messages = await this.api.getMessages(this.store.conversationId!);
    this.assertActive(generation);
    this.store.loadHistory(messages);
    this.initialized = true;
  }

  private run<T>(action: (generation: number) => Promise<T>): Promise<T> {
    const task = this.queue.then(async () => {
      const generation = this.generation;
      try {
        this.assertActive(generation);
        const result = await action(generation);
        this.assertActive(generation);
        this.scheduleAnonymousExpiry();
        this.assertActive(generation);
        return result;
      } catch (error) {
        const failure = operationError(error);
        if (!this.destroyed && !this.ended && generation === this.generation) {
          this.handleError(failure);
        }
        throw failure;
      }
    }).finally(() => {
      this.updatePending(-1);
    });
    this.queue = task.then(() => undefined, () => undefined);
    // A busy listener can start another operation synchronously.
    this.updatePending(1);
    return task;
  }

  private updatePending(delta: 1 | -1): void {
    const wasBusy = this.pendingOperations > 0;
    this.pendingOperations = Math.max(0, this.pendingOperations + delta);
    const isBusy = this.pendingOperations > 0;
    if (!this.destroyed && wasBusy !== isBusy) {
      for (const listener of [...this.busyListeners]) {
        listener(isBusy);
      }
    }
  }

  private assertActive(generation = this.generation): void {
    if (this.destroyed) {
      throw clientError("INVALID_REQUEST", "The chatbot has been destroyed.");
    }
    if (this.ended || generation !== this.generation) {
      throw clientError("UNAUTHORIZED", "The SDK session has ended.", 401);
    }
  }

  private handleError(error: ChatbotError): void {
    if (["UNAUTHORIZED", "TOKEN_EXPIRED", "SESSION_INACTIVE", "FORBIDDEN", "CONVERSATION_NOT_FOUND"].includes(error.code)) {
      this.initialized = false;
      this.store.clearSession({ preserveConversation: this.hints.kind === "authenticated" && error.code !== "CONVERSATION_NOT_FOUND" });
      if (this.hints.kind === "anonymous" || error.code !== "CONVERSATION_NOT_FOUND") {
        this.ended = true;
        this.generation++;
        this.clearExpiryTimer();
      }
    }
    this.events.emit("error", error);
  }

  private scheduleAnonymousExpiry(): void {
    this.clearExpiryTimer();
    if (this.hints.kind !== "anonymous" || this.ended || this.destroyed) {
      return;
    }
    const remaining = (this.api.sessionExpiresAt ?? 0) - Date.now();
    if (remaining <= 0) {
      throw clientError("TOKEN_EXPIRED", "The anonymous SDK session expired.", 401);
    }
    // Re-read the current token when the timer fires: pre-expiry refresh may extend it.
    this.expiryTimer = globalThis.setTimeout(() => {
      try {
        this.scheduleAnonymousExpiry();
      } catch (error) {
        this.handleError(operationError(error));
      }
    }, Math.min(remaining, 2_147_483_647));
  }

  private clearExpiryTimer(): void {
    if (this.expiryTimer !== undefined) {
      globalThis.clearTimeout(this.expiryTimer);
      this.expiryTimer = undefined;
    }
  }
}

function sessionHints(token: string, botId: string): SessionHints {
  const claims = typeof token === "string" ? decodeTokenClaims(token) : null;
  if (!claims || claims.bot_id !== botId) {
    throw clientError("UNAUTHORIZED", "The SDK token does not match the configured bot.", 401);
  }
  const userId = optionalClaim(claims.user_id);
  const externalUserId = optionalClaim(claims.external_user_id);
  const conversationId = optionalClaim(claims.conversation_id);
  if (claims.session_kind === "anonymous" && !userId && !externalUserId && !conversationId) {
    if (typeof claims.exp === "number" && Number.isFinite(claims.exp * 1000)) {
      return { kind: "anonymous" };
    }
  } else if (claims.session_kind === "authenticated" && Boolean(userId) !== Boolean(externalUserId)) {
    return { kind: "authenticated", userId, externalUserId, conversationId };
  }
  throw clientError("UNAUTHORIZED", "The SDK token has invalid session claims.", 401);
}

function optionalClaim(value: unknown): string | undefined {
  if (value === undefined || value === null) {
    return undefined;
  }
  if (typeof value !== "string" || !value.trim()) {
    throw clientError("UNAUTHORIZED", "The SDK token has invalid session claims.", 401);
  }
  return value.trim();
}

function clientError(code: ChatbotErrorCode, message: string, status?: number): ChatbotError {
  return Object.assign(new Error(message), { name: "ChatbotError", code, status });
}

function operationError(error: unknown): ChatbotError {
  if (error instanceof Error && "code" in error && typeof error.code === "string") {
    return error as ChatbotError;
  }
  return clientError("SERVER_ERROR", "The chatbot operation failed.");
}
