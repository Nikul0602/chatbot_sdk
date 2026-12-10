import { afterEach, describe, expect, it, vi } from "vitest";

import { ConversationStore } from "../src/conversation_store";
import type { ConversationState, ConversationStorage, ConversationStoreOptions } from "../src/conversation_store";
import type { Message } from "../src/types";

function memoryStorage() {
  const values = new Map<string, string>();
  return {
    values,
    getItem: vi.fn((key: string) => values.get(key) ?? null),
    setItem: vi.fn((key: string, value: string) => { values.set(key, value); }),
    removeItem: vi.fn((key: string) => { values.delete(key); }),
  } satisfies ConversationStorage & { values: Map<string, string> };
}

const authenticated = {
  endpoint: "https://api.example.test",
  bot_id: "bot-1",
  session_kind: "authenticated",
  external_user_id: "visitor-1",
} as const;

const message: Message = {
  id: "message-1", role: "user", content: "Hello", created_at: "2026-12-09T00:00:00Z",
};

afterEach(() => { vi.unstubAllGlobals(); });

describe("ConversationStore persistence", () => {
  it("restores only an authenticated conversation ID, keeping messages in memory", () => {
    const storage = memoryStorage();
    const first = new ConversationStore({ ...authenticated, storage });
    expect(first.conversationId).toBeUndefined();
    first.setConversationId("conversation-1");
    first.addMessage(message);

    const restored = new ConversationStore({ ...authenticated, storage });
    expect(restored.conversationId).toBe("conversation-1");
    expect(restored.messages).toEqual([]);
    expect([...storage.values.values()]).toEqual(["conversation-1"]);
    expect(storage.setItem).toHaveBeenCalledTimes(1);
  });

  it.each([
    { ...authenticated, endpoint: "https://other.example.test" },
    { ...authenticated, endpoint: "https://api.example.test/other-installation" },
    { ...authenticated, bot_id: "other-bot" },
    { ...authenticated, external_user_id: "other-visitor" },
    { endpoint: authenticated.endpoint, bot_id: authenticated.bot_id, session_kind: "authenticated", user_id: "visitor-1" },
  ] satisfies ConversationStoreOptions[])("isolates the saved ID for scope %j", (scope) => {
    const storage = memoryStorage();
    new ConversationStore({ ...authenticated, storage }).setConversationId("conversation-1");
    const other = new ConversationStore({ ...scope, storage });
    expect(other.conversationId).toBeUndefined();
    other.setConversationId("conversation-2");
    expect(new ConversationStore({ ...authenticated, storage }).conversationId).toBe("conversation-1");
  });

  it("restores a platform user's ID and normalizes the API endpoint spelling", () => {
    const storage = memoryStorage();
    const options = {
      endpoint: authenticated.endpoint, bot_id: "bot-1", session_kind: "authenticated", user_id: "platform-user",
    } as const;
    new ConversationStore({ ...options, storage }).setConversationId("conversation-1");
    expect(new ConversationStore({
      ...options, endpoint: `${options.endpoint}/api/v1/`, storage,
    }).conversationId).toBe("conversation-1");
  });

  it("uses an explicit authenticated ID instead of a saved ID", () => {
    const storage = memoryStorage();
    new ConversationStore({ ...authenticated, storage }).setConversationId("old-conversation");
    const store = new ConversationStore({ ...authenticated, storage, conversation_id: "new-conversation" });
    expect(store.conversationId).toBe("new-conversation");
    expect(new ConversationStore({ ...authenticated, storage }).conversationId).toBe("new-conversation");
  });

  it("keeps anonymous visits temporary without reading or changing storage", () => {
    const storage = memoryStorage();
    const options = { endpoint: authenticated.endpoint, bot_id: "bot-1", session_kind: "anonymous", storage } as const;
    const first = new ConversationStore(options);
    first.setConversationId("anonymous-conversation");
    first.loadHistory([message]);
    expect(first.conversationId).toBe("anonymous-conversation");
    expect(first.messages).toEqual([message]);
    expect(new ConversationStore(options).conversationId).toBeUndefined();
    first.clearSession();
    expect(first.conversationId).toBeUndefined();
    expect(first.messages).toEqual([]);
    expect(storage.getItem).not.toHaveBeenCalled();
    expect(storage.setItem).not.toHaveBeenCalled();
    expect(storage.removeItem).not.toHaveBeenCalled();
  });

  it("clears the saved local reference without removing another actor's saved ID", () => {
    const storage = memoryStorage();
    const store = new ConversationStore({ ...authenticated, storage });
    store.setConversationId("conversation-1");
    store.addMessage(message);
    const otherOptions = { ...authenticated, storage, external_user_id: "visitor-2" };
    new ConversationStore(otherOptions).setConversationId("conversation-2");
    store.clearSession();
    store.clearSession();
    expect(store.conversationId).toBeUndefined();
    expect(store.messages).toEqual([]);
    expect(new ConversationStore({ ...authenticated, storage }).conversationId).toBeUndefined();
    expect(new ConversationStore(otherOptions).conversationId).toBe("conversation-2");
  });

  it("uses browser localStorage by default and permits disabling it", () => {
    const storage = memoryStorage();
    vi.stubGlobal("localStorage", storage);
    new ConversationStore(authenticated).setConversationId("conversation-1");
    expect(new ConversationStore(authenticated).conversationId).toBe("conversation-1");
    const memoryOnly = new ConversationStore({ ...authenticated, storage: null });
    expect(memoryOnly.conversationId).toBeUndefined();
    memoryOnly.setConversationId("memory-only");
    memoryOnly.clearSession();
    expect(new ConversationStore(authenticated).conversationId).toBe("conversation-1");
  });

  it("can clear visit memory while retaining the authenticated resumption hint", () => {
    const storage = memoryStorage();
    const store = new ConversationStore({ ...authenticated, storage });
    store.setConversationId("conversation-1");
    store.addMessage(message);
    store.clearSession({ preserveConversation: true });
    expect(store.conversationId).toBeUndefined();
    expect(store.messages).toEqual([]);
    expect(new ConversationStore({ ...authenticated, storage }).conversationId).toBe("conversation-1");
  });

  it("works without browser storage", () => {
    vi.stubGlobal("localStorage", undefined);
    const store = new ConversationStore(authenticated);
    store.setConversationId("conversation-1");
    store.addMessage(message);
    expect(store.messages).toEqual([message]);
    store.clearSession();
    expect(store.conversationId).toBeUndefined();
    expect(store.messages).toEqual([]);
  });

  it("works when reading the browser storage property itself is blocked", () => {
    vi.stubGlobal("localStorage", undefined);
    Object.defineProperty(globalThis, "localStorage", {
      configurable: true, get() { throw new Error("Storage disabled"); },
    });
    const store = new ConversationStore(authenticated);
    store.setConversationId("conversation-1");
    store.addMessage(message);
    expect(store.messages).toEqual([message]);
    expect(store.conversationId).toBe("conversation-1");
  });

  it("keeps memory usable when storage reads, writes, and removals throw", () => {
    const blocked = () => { throw new Error("Storage blocked"); };
    const store = new ConversationStore({
      ...authenticated, storage: { getItem: blocked, setItem: blocked, removeItem: blocked },
    });
    store.setConversationId("conversation-1");
    store.addMessage(message);
    expect(store.conversationId).toBe("conversation-1");
    expect(store.messages).toEqual([message]);
    store.clearSession();
    expect(store.conversationId).toBeUndefined();
    expect(store.messages).toEqual([]);
  });

  it.each(["", "   "])("ignores a blank saved ID (%j)", (saved) => {
    const storage = memoryStorage();
    storage.getItem.mockReturnValue(saved);
    expect(new ConversationStore({ ...authenticated, storage }).conversationId).toBeUndefined();
  });

  it.each([
    { ...authenticated, endpoint: " " },
    { ...authenticated, bot_id: " " },
    { ...authenticated, external_user_id: " " },
  ])("rejects an empty persistence scope (%j)", (options) => {
    expect(() => new ConversationStore(options)).toThrow(TypeError);
  });

  it("rejects mixed or missing actors passed by an untyped caller", () => {
    for (const actor of [{}, { user_id: "platform-user", external_user_id: "visitor" }, {
      user_id: "", external_user_id: "visitor",
    }]) {
      const options = {
        endpoint: authenticated.endpoint, bot_id: "bot-1", session_kind: "authenticated", ...actor,
      } as unknown as ConversationStoreOptions;
      expect(() => new ConversationStore(options)).toThrow(TypeError);
    }
  });
});

describe("ConversationStore messages and notifications", () => {
  function store() {
    return new ConversationStore({ endpoint: authenticated.endpoint, bot_id: "bot-1", session_kind: "anonymous" });
  }

  it("replaces history, appends messages in order, and notifies with current state", () => {
    const state = store();
    const listener = vi.fn<(state: ConversationState) => void>();
    state.subscribe(listener);
    state.setConversationId("conversation-1");
    state.loadHistory([message]);
    const reply: Message = { ...message, id: "message-2", role: "assistant", content: "Hi" };
    state.addMessage(reply);
    expect(listener).toHaveBeenLastCalledWith({ conversation_id: "conversation-1", messages: [message, reply] });
    state.loadHistory([reply]);
    expect(state.messages).toEqual([reply]);
    state.addMessages([message, reply]);
    expect(state.messages).toEqual([reply, message, reply]);
    state.clearSession();
    expect(listener).toHaveBeenLastCalledWith({ conversation_id: undefined, messages: [] });
    expect(listener).toHaveBeenCalledTimes(6);
    state.clearSubscribers();
    state.addMessage(message);
    expect(listener).toHaveBeenCalledTimes(6);
  });

  it("clears old messages when switching conversation and preserves them for the same ID", () => {
    const state = store();
    state.setConversationId("conversation-1");
    state.loadHistory([message]);
    state.setConversationId("conversation-1");
    expect(state.messages).toEqual([message]);
    state.setConversationId("conversation-2");
    expect(state.messages).toEqual([]);
  });

  it("copies input and output messages so callers and listeners cannot mutate the store", () => {
    const state = store();
    const input = [{ ...message }];
    state.loadHistory(input);
    input[0]!.content = "changed input";
    input.push({ ...message });
    const read = state.messages;
    read[0]!.content = "changed snapshot";
    read.length = 0;
    expect(state.messages).toEqual([message]);
    state.subscribe((snapshot) => { snapshot.messages[0]!.content = "changed listener"; });
    const observer = vi.fn();
    state.subscribe(observer);
    const reply = { ...message, id: "message-2" };
    state.addMessage(reply);
    reply.content = "changed appended input";
    expect(state.messages).toEqual([message, { ...message, id: "message-2" }]);
    expect(observer).toHaveBeenCalledWith({
      conversation_id: undefined, messages: [message, { ...message, id: "message-2" }],
    });
  });

  it("unsubscribes idempotently and keeps duplicate registrations independent", () => {
    const state = store();
    const handler = vi.fn();
    const unsubscribe = state.subscribe(handler);
    const unsubscribeSecond = state.subscribe(handler);
    unsubscribe();
    unsubscribe();
    state.addMessage(message);
    expect(handler).toHaveBeenCalledTimes(1);
    unsubscribeSecond();
    state.clearSession();
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("rejects an empty ID without losing the current conversation or messages", () => {
    const state = store();
    state.setConversationId("conversation-1");
    state.loadHistory([message]);
    expect(() => state.setConversationId(" ")).toThrow(TypeError);
    expect(state.conversationId).toBe("conversation-1");
    expect(state.messages).toEqual([message]);
  });
});
