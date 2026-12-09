import { describe, expect, it, vi } from "vitest";

import { EventEmitter } from "../src/event_emitter";
import type { ChatbotError, ChatbotEventMap, Message } from "../src/types";

const message: Message = {
  id: "message-1",
  role: "assistant",
  content: "Hello",
  created_at: "2026-12-07T00:00:00Z",
};

describe("EventEmitter", () => {
  it("dispatches typed payloads to listeners for the matching event", () => {
    const emitter = new EventEmitter();
    const messageHandler = vi.fn((payload: Message) => payload.id);
    const conversationHandler = vi.fn(
      (payload: ChatbotEventMap["conversation_created"]) => payload.conversation_id,
    );

    emitter.on("message", messageHandler);
    emitter.on("conversation_created", conversationHandler);
    emitter.emit("message", message);
    emitter.emit("conversation_created", { conversation_id: "conversation-1" });

    expect(messageHandler).toHaveBeenCalledTimes(1);
    expect(messageHandler).toHaveBeenCalledWith(message);
    expect(conversationHandler).toHaveBeenCalledTimes(1);
    expect(conversationHandler).toHaveBeenCalledWith({
      conversation_id: "conversation-1",
    });
  });

  it("supports events without payloads", () => {
    const emitter = new EventEmitter();
    const openHandler = vi.fn();
    const closeHandler = vi.fn();

    emitter.on("open", openHandler);
    emitter.on("close", closeHandler);
    emitter.emit("open", undefined);
    emitter.emit("close", undefined);

    expect(openHandler).toHaveBeenCalledTimes(1);
    expect(openHandler).toHaveBeenCalledWith(undefined);
    expect(closeHandler).toHaveBeenCalledTimes(1);
    expect(closeHandler).toHaveBeenCalledWith(undefined);
  });

  it("dispatches typed error payloads", () => {
    const emitter = new EventEmitter();
    const error = Object.assign(new Error("Connection failed"), {
      code: "NETWORK_ERROR" as const,
    }) satisfies ChatbotError;
    const errorHandler = vi.fn((payload: ChatbotError) => payload.code);

    emitter.on("error", errorHandler);
    emitter.emit("error", error);

    expect(errorHandler).toHaveBeenCalledTimes(1);
    expect(errorHandler).toHaveBeenCalledWith(error);
  });

  it("returns an idempotent unsubscribe function for an individual subscription", () => {
    const emitter = new EventEmitter();
    const firstHandler = vi.fn();
    const secondHandler = vi.fn();
    const unsubscribeFirst = emitter.on("open", firstHandler);
    emitter.on("open", secondHandler);

    unsubscribeFirst();
    unsubscribeFirst();
    emitter.emit("open", undefined);

    expect(firstHandler).not.toHaveBeenCalled();
    expect(secondHandler).toHaveBeenCalledTimes(1);
    expect(secondHandler).toHaveBeenCalledWith(undefined);
  });

  it("allows the same handler to be subscribed more than once", () => {
    const emitter = new EventEmitter();
    const handler = vi.fn();
    const unsubscribeFirst = emitter.on("close", handler);
    emitter.on("close", handler);

    unsubscribeFirst();
    emitter.emit("close", undefined);

    expect(handler).toHaveBeenCalledTimes(1);
    expect(handler).toHaveBeenCalledWith(undefined);
  });

  it("removes all listeners without letting old unsubscribes remove new subscriptions", () => {
    const emitter = new EventEmitter();
    const oldHandler = vi.fn();
    const unsubscribe = emitter.on("open", oldHandler);
    emitter.removeAllListeners();
    const newHandler = vi.fn();
    emitter.on("open", newHandler);
    unsubscribe();
    emitter.emit("open", undefined);
    expect(oldHandler).not.toHaveBeenCalled();
    expect(newHandler).toHaveBeenCalledTimes(1);
  });
});
