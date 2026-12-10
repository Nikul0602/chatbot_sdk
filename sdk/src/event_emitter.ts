import type { ChatbotEventMap } from "./types";

type EventName = keyof ChatbotEventMap;
type EventListener = (payload: unknown) => void;

export class EventEmitter {
  private readonly listeners = new Map<EventName, Set<EventListener>>();

  on<K extends EventName>(
    event: K,
    handler: (payload: ChatbotEventMap[K]) => void,
  ): () => void {
    let eventListeners = this.listeners.get(event);
    if (!eventListeners) {
      eventListeners = new Set<EventListener>();
      this.listeners.set(event, eventListeners);
    }

    const listener: EventListener = (payload) => {
      handler(payload as ChatbotEventMap[K]);
    };
    eventListeners.add(listener);

    let subscribed = true;
    return () => {
      if (!subscribed) {
        return;
      }
      subscribed = false;

      eventListeners.delete(listener);
      if (eventListeners.size === 0 && this.listeners.get(event) === eventListeners) {
        this.listeners.delete(event);
      }
    };
  }

  emit<K extends EventName>(event: K, payload: ChatbotEventMap[K]): void {
    const eventListeners = this.listeners.get(event);
    if (!eventListeners) {
      return;
    }

    for (const listener of [...eventListeners]) {
      listener(payload);
    }
  }

  removeAllListeners(): void {
    this.listeners.clear();
  }
}
