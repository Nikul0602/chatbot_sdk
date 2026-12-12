import type { Message } from "./types";

export interface ConversationStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export type ConversationStoreOptions = {
  endpoint: string;
  bot_id: string;
  /** Omit to use browser localStorage; null disables persistence. */
  storage?: ConversationStorage | null;
} & (
  | { session_kind: "anonymous"; conversation_id?: never; user_id?: never; external_user_id?: never }
  | {
    session_kind: "authenticated";
    conversation_id?: string;
  } & (
    | { user_id: string; external_user_id?: never }
    | { user_id?: never; external_user_id: string }
  )
);

export interface ConversationState {
  conversation_id: string | undefined;
  messages: Message[];
}

/** Local state only. Restored IDs are hints; the backend must authorize access. */
export class ConversationStore {
  private currentConversationId: string | undefined;
  private currentMessages: Message[] = [];
  private readonly listeners = new Set<(state: ConversationState) => void>();
  private readonly storage: ConversationStorage | null;
  private readonly storageKey: string | undefined;

  constructor(options: ConversationStoreOptions) {
    this.storage = null;
    this.storageKey = undefined;
    const endpoint = options.endpoint.trim().replace(/\/+$/, "");
    const botId = options.bot_id.trim();
    if (!endpoint || !botId) {
      throw new TypeError("An endpoint and bot ID are required for conversation state.");
    }
    if (options.session_kind === "anonymous") {
      return;
    }
    if (options.session_kind !== "authenticated") {
      throw new TypeError("A valid session kind is required for conversation state.");
    }

    // These identities scope a local cache, never authorize requests.
    const userId = options.user_id?.trim();
    const externalUserId = options.external_user_id?.trim();
    const hasUser = options.user_id !== undefined;
    const hasExternalUser = options.external_user_id !== undefined;
    if (hasUser === hasExternalUser || !(hasUser ? userId : externalUserId)) {
      throw new TypeError("Authenticated conversation state requires exactly one actor.");
    }
    const apiEndpoint = endpoint.endsWith("/api/v1") ? endpoint : `${endpoint}/api/v1`;
    this.storageKey = `chatbot:conversation:v1:${JSON.stringify([
      apiEndpoint, botId, hasUser ? "user" : "external", hasUser ? userId : externalUserId,
    ])}`;
    this.storage = options.storage === undefined ? browserStorage() : options.storage;
    if (options.conversation_id !== undefined) {
      this.currentConversationId = conversationId(options.conversation_id);
      this.persistConversationId();
    } else {
      try {
        const saved = this.storage?.getItem(this.storageKey);
        this.currentConversationId = saved?.trim() || undefined;
      } catch {
        // Storage may be unavailable or blocked; keep working in memory.
      }
    }
  }

  get conversationId(): string | undefined {
    return this.currentConversationId;
  }

  get messages(): Message[] {
    return this.currentMessages.map((message) => ({ ...message }));
  }

  setConversationId(id: string): void {
    const nextId = conversationId(id);
    if (nextId === this.currentConversationId) {
      return;
    }
    this.currentConversationId = nextId;
    this.currentMessages = [];
    this.persistConversationId();
    this.notify();
  }

  loadHistory(messages: readonly Message[]): void {
    this.currentMessages = messages.map((message) => ({ ...message }));
    this.notify();
  }

  addMessage(message: Message): void {
    this.addMessages([message]);
  }

  addMessages(messages: readonly Message[]): void {
    for (const message of messages) {
      this.currentMessages.push({ ...message });
    }
    this.notify();
  }

  addNewMessages(messages: readonly Message[]): Message[] {
    const existingIds = new Set(this.currentMessages.map(({ id }) => id));
    const added = messages.filter(({ id }) => !existingIds.has(id));
    if (added.length > 0) {
      this.addMessages(added);
    }
    return added;
  }

  /** Clear memory; preserve an authenticated resumption hint when ending a visit. */
  clearSession(options: { preserveConversation?: boolean } = {}): void {
    this.currentConversationId = undefined;
    this.currentMessages = [];
    if (this.storageKey !== undefined && !options.preserveConversation) {
      try {
        this.storage?.removeItem(this.storageKey);
      } catch {
        // Clearing memory must still succeed when persistence is blocked.
      }
    }
    this.notify();
  }

  subscribe(handler: (state: ConversationState) => void): () => void {
    const listener = (state: ConversationState) => handler(state);
    this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  }

  clearSubscribers(): void {
    this.listeners.clear();
  }

  private persistConversationId(): void {
    if (this.storageKey !== undefined && this.currentConversationId !== undefined) {
      try {
        this.storage?.setItem(this.storageKey, this.currentConversationId);
      } catch {
        // Quota and privacy restrictions should not prevent an active chat.
      }
    }
  }

  private notify(): void {
    for (const listener of [...this.listeners]) {
      listener({ conversation_id: this.currentConversationId, messages: this.messages });
    }
  }
}

function browserStorage(): ConversationStorage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

function conversationId(id: string): string {
  const normalized = id.trim();
  if (!normalized) {
    throw new TypeError("A conversation ID cannot be empty.");
  }
  return normalized;
}
