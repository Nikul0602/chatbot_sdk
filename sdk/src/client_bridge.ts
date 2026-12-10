import type { Chatbot } from "./client";
import type { ChatbotError, ChatbotTheme, Message } from "./types";

export const MAX_MESSAGE_LENGTH = 4000;

export interface ClientUiOptions {
  initially_open?: boolean;
  welcome_message?: string;
  placeholder?: string;
  theme?: ChatbotTheme;
}

export interface ClientMessageCallbacks {
  render: (messages: readonly Message[]) => void;
  announce: (reply: Message) => void;
  onError?: (error: ChatbotError) => void;
  onBusyChange?: (busy: boolean) => void;
}

export interface ClientBridge {
  uiOptions: ClientUiOptions;
  isBusy: () => boolean;
  subscribe: (callbacks: ClientMessageCallbacks) => () => void;
}

const clientBridges = new WeakMap<Chatbot, ClientBridge>();

export function isValidMessageContent(content: string): boolean {
  return typeof content === "string"
    && content.trim().length > 0
    && Array.from(content).length <= MAX_MESSAGE_LENGTH;
}

export function registerClientBridge(client: Chatbot, bridge: ClientBridge): void {
  clientBridges.set(client, bridge);
}

export function unregisterClientBridge(client: Chatbot): void {
  clientBridges.delete(client);
}

export function getClientUiOptions(client: Chatbot): ClientUiOptions | undefined {
  const options = clientBridges.get(client)?.uiOptions;
  if (!options) {
    return undefined;
  }
  return {
    ...options,
    theme: options.theme ? { ...options.theme } : undefined,
  };
}

export function isClientBusy(client: Chatbot): boolean {
  return clientBridges.get(client)?.isBusy() ?? false;
}

export function subscribeToClientMessages(
  client: Chatbot,
  callbacks: ClientMessageCallbacks,
): () => void {
  return clientBridges.get(client)?.subscribe(callbacks) ?? (() => {});
}
