import type { Chatbot } from "../client";
import {
  getClientUiOptions, isClientActive, isClientBusy, isClientInitializing, notifyClientVisibility,
  subscribeToClientMessages,
} from "../client_bridge";
import type { ChatbotErrorCode } from "../types";
import { MessageInput, type MessageInputChange } from "./message_input";
import { MessageList } from "./message_list";
import { applyWidgetTheme, widgetStyles } from "./styles";

const tagName = "chatbot-widget";
type ChatAction = "load" | "send" | "end";

interface ChatFailure {
  message: string;
  action?: ChatAction;
  conversationId?: string;
  retryable: boolean;
}

interface EndAction {
  state: "pending" | "completed" | "failed";
}

const retryableCodes = new Set<ChatbotErrorCode>([
  "NETWORK_ERROR", "RATE_LIMITED", "AI_PROVIDER_ERROR", "SERVER_ERROR", "MESSAGE_IN_PROGRESS",
]);

const retryLabels: Record<ChatAction, string> = {
  load: "Retry loading chat",
  send: "Retry sending message",
  end: "Retry ending chat",
};

export interface ChatWidget extends HTMLElement {
  client: Chatbot | undefined;
  readonly isOpen: boolean;
  setOpen(open: boolean): void;
}

type ChatWidgetConstructor = new () => ChatWidget;

function createWidgetConstructor(view: Window & typeof globalThis): ChatWidgetConstructor {
  return class ChatWidgetElement extends view.HTMLElement implements ChatWidget {
    static observedAttributes = ["hidden"];

    private readonly launcher: HTMLButtonElement;
    private readonly panel: HTMLElement;
    private readonly messageList: MessageList;
    private readonly messageInput: MessageInput;
    private readonly welcome: HTMLParagraphElement;
    private readonly progress: HTMLDivElement;
    private readonly liveStatus: HTMLDivElement;
    private readonly errorBanner: HTMLDivElement;
    private readonly errorMessage: HTMLDivElement;
    private readonly liveError: HTMLDivElement;
    private readonly retryButton: HTMLButtonElement;
    private readonly endButton: HTMLButtonElement;
    private readonly themeOverrides: HTMLStyleElement;
    private readonly initializing = new WeakSet<Chatbot>();
    private attachedClient: Chatbot | undefined;
    private unsubscribeClient: (() => void) | undefined;
    private failure: ChatFailure | undefined;
    private endAction: EndAction | undefined;

    constructor() {
      super();
      const shadow = this.attachShadow({ mode: "open" });
      const document = this.ownerDocument;
      const styles = document.createElement("style");
      styles.textContent = widgetStyles;
      this.themeOverrides = document.createElement("style");
      this.themeOverrides.textContent = ":host {}";

      this.launcher = document.createElement("button");
      this.launcher.className = "chat-launcher";
      this.launcher.type = "button";
      this.launcher.setAttribute("aria-controls", "chat-panel");
      this.launcher.addEventListener("click", () => this.setOpen(this.panel.hidden));

      this.panel = document.createElement("section");
      this.panel.className = "chat-panel";
      this.panel.id = "chat-panel";
      this.panel.setAttribute("aria-labelledby", "chat-title");
      const title = document.createElement("h2");
      title.className = "chat-title";
      title.id = "chat-title";
      title.textContent = "Chat";
      this.endButton = document.createElement("button");
      this.endButton.className = "chat-end";
      this.endButton.type = "button";
      this.endButton.textContent = "End chat";
      this.endButton.setAttribute("aria-label", "End chat");
      this.endButton.addEventListener("click", () => this.endChat());
      const header = document.createElement("header");
      header.className = "chat-header";
      header.append(title, this.endButton);

      this.progress = document.createElement("div");
      this.progress.className = "chat-progress";
      this.progress.setAttribute("aria-hidden", "true");
      this.liveStatus = createLiveRegion(document, "status");

      this.errorBanner = document.createElement("div");
      this.errorBanner.className = "chat-error";
      this.errorMessage = document.createElement("div");
      this.errorMessage.id = "chat-error-text";
      this.errorMessage.setAttribute("aria-hidden", "true");
      this.liveError = createLiveRegion(document, "alert");
      this.retryButton = document.createElement("button");
      this.retryButton.className = "chat-retry";
      this.retryButton.type = "button";
      this.retryButton.textContent = "Retry";
      this.retryButton.setAttribute("aria-describedby", this.errorMessage.id);
      this.retryButton.addEventListener("click", () => this.retryFailure());
      this.errorBanner.append(this.errorMessage, this.retryButton);

      this.welcome = document.createElement("p");
      this.welcome.className = "chat-welcome";
      this.messageList = new MessageList(document);
      this.messageInput = new MessageInput(document, (change) => this.handleInputChange(change));
      this.panel.append(
        header, this.welcome, this.messageList.transcript, this.messageList.announcement,
        this.progress, this.errorBanner, this.messageInput.form,
      );

      this.setOpen(false);
      // Keep both live regions mounted when the chat panel is collapsed.
      shadow.append(styles, this.themeOverrides, this.launcher, this.panel, this.liveStatus, this.liveError);
      shadow.addEventListener("keydown", (event) => {
        const keyView = this.ownerDocument.defaultView;
        if (keyView && event instanceof keyView.KeyboardEvent && event.key === "Escape" && !event.isComposing
          && !event.defaultPrevented && !this.panel.hidden) {
          event.preventDefault();
          event.stopPropagation();
          this.setOpen(false);
        }
      });
      this.upgradeProperty("client");
    }

    get client(): Chatbot | undefined {
      return this.attachedClient;
    }

    set client(client: Chatbot | undefined) {
      if (this.attachedClient !== client) {
        this.attachedClient = client;
        this.failure = undefined;
        this.endAction = undefined;
        this.bindClient(this.isConnected ? client : undefined);
        this.initializeOpenClient();
      }
    }

    get isOpen(): boolean {
      return !this.panel.hidden;
    }

    connectedCallback(): void {
      this.bindClient(this.attachedClient);
      if (!this.messageInput.isSending) {
        this.initializeOpenClient();
      }
    }

    disconnectedCallback(): void {
      this.unsubscribeClient?.();
      this.unsubscribeClient = undefined;
      this.messageList.clearAnnouncement();
    }

    attributeChangedCallback(name: string): void {
      if (name !== "hidden") {
        return;
      }
      if (this.hidden) {
        this.messageList.clearAnnouncement();
      } else if (!this.panel.hidden) {
        this.messageList.scrollToLatest();
      }
      this.refreshFeedback();
    }

    private bindClient(client: Chatbot | undefined): void {
      const focused = this.shadowRoot!.activeElement;
      this.unsubscribeClient?.();
      const options = client && getClientUiOptions(client);
      applyWidgetTheme(this, this.themeOverrides, options?.theme);
      this.welcome.textContent = options?.welcome_message ?? "";
      this.messageList.clearAnnouncement();
      this.messageList.render(client?.messages ?? []);
      this.messageInput.setClient(client);
      this.unsubscribeClient = client ? subscribeToClientMessages(client, {
        render: (messages) => {
          this.messageList.render(messages);
          this.refreshFeedback();
        },
        announce: (reply) => {
          if (!this.panel.hidden && !this.hidden) {
            this.messageList.announce(reply);
          }
        },
        onBusyChange: () => this.refreshFeedback(),
        onInitializingChange: () => this.refreshFeedback(),
        onError: (error) => {
          // The widget handles failures from its own actions when their promises settle.
          if (this.endAction?.state !== "pending" && !this.initializing.has(client)
            && (!this.messageInput.isSending || !isClientActive(client))) {
            this.failure = chatFailure(error);
          }
          this.refreshFeedback();
        },
      }) : undefined;
      this.refreshFeedback(focused);
    }

    setOpen(open: boolean): void {
      const expanded = String(open);
      const changed = this.launcher.getAttribute("aria-expanded") !== expanded;
      const restoreFocus = !open && this.panel.contains(this.shadowRoot!.activeElement);
      const label = open ? "Close chat" : "Open chat";
      this.launcher.setAttribute("aria-expanded", expanded);
      this.launcher.setAttribute("aria-label", label);
      this.launcher.textContent = label;
      if (restoreFocus) {
        this.launcher.focus();
      }
      this.panel.hidden = !open;
      if (open) {
        this.messageList.scrollToLatest();
      } else {
        this.messageList.clearAnnouncement();
      }
      this.refreshFeedback();
      if (changed && this.attachedClient) {
        notifyClientVisibility(this.attachedClient, open);
      }
      this.initializeOpenClient();
    }

    private initializeOpenClient(): void {
      const client = this.attachedClient;
      if (!this.isConnected || this.panel.hidden || !client
        || !isClientActive(client) || this.initializing.has(client)
        || this.failure?.action === "send") {
        return;
      }

      if (this.failure?.action === "load") {
        this.failure = undefined;
      }
      this.initializing.add(client);
      this.refreshFeedback();
      void client.initialize().then(() => {
        // A queued initialize must not erase a send error that arrived while it waited.
        if (this.attachedClient === client && !this.endAction && this.failure?.action !== "send") {
          this.failure = undefined;
        }
      }, (error: unknown) => {
        if (this.attachedClient === client && !this.endAction) {
          this.failure = chatFailure(error, "load");
        }
      }).finally(() => {
        this.initializing.delete(client);
        if (this.attachedClient === client) {
          this.refreshFeedback();
        }
      });
    }

    private handleInputChange(change: MessageInputChange): void {
      if (change.kind === "sending" || (change.kind === "edit" && this.failure?.action === "send")) {
        this.failure = undefined;
      } else if (change.kind === "failed") {
        this.failure = {
          ...chatFailure(change.error, "send"),
          conversationId: this.attachedClient?.conversation_id,
        };
      }
      this.refreshFeedback();
    }

    private endChat(): void {
      const client = this.attachedClient;
      if (!this.isConnected || !client || (this.endAction && this.endAction.state !== "failed")) {
        return;
      }

      const action: EndAction = { state: "pending" };
      this.endAction = action;
      this.failure = undefined;
      this.refreshFeedback();
      void client.end_session().then(() => {
        if (this.endAction === action) {
          action.state = "completed";
        }
      }, (error: unknown) => {
        if (this.endAction === action) {
          action.state = "failed";
          this.failure = chatFailure(error, "end");
        }
      }).finally(() => this.refreshFeedback());
    }

    private retryFailure(): void {
      if (this.retryButton.disabled) {
        return;
      }
      switch (this.failure?.action) {
        case "load": this.initializeOpenClient(); break;
        case "send":
          if (this.retryButton.matches(":focus")) {
            this.messageInput.focus();
          }
          this.messageInput.retry();
          break;
        case "end": this.endChat(); break;
      }
    }

    private refreshFeedback(focused = this.shadowRoot!.activeElement): void {
      this.messageInput.refresh();
      const client = this.isConnected ? this.attachedClient : undefined;
      const active = client !== undefined && isClientActive(client);
      const initializing = active && isClientInitializing(client);
      const loading = initializing || (active && this.initializing.has(client));
      const ending = this.endAction?.state === "pending";

      this.welcome.hidden = !active || loading || !this.welcome.textContent
        || this.messageList.transcript.childElementCount > 0;
      this.endButton.hidden = !active && !ending;
      this.endButton.disabled = ending;
      const status = ending ? "Ending chat…"
        : this.endAction?.state === "completed" ? "Chat ended."
        : this.messageInput.isSending ? "Sending message…"
        : loading ? "Loading chat…"
        : "";
      const announce = this.isConnected && !this.hidden && !this.panel.hidden;
      updateText(this.progress, status);
      updateText(this.liveStatus, announce ? status : "");

      if (initializing && this.failure?.action === "load") {
        this.failure = undefined;
      } else if (this.failure?.action === "send"
        && this.failure.conversationId !== this.attachedClient?.conversation_id) {
        this.failure = undefined;
      }
      const failure = this.failure;
      const canRetry = failure?.retryable === true && (active || failure.action === "end");
      this.errorBanner.hidden = !failure;
      const message = failure?.message ?? "";
      updateText(this.errorMessage, message);
      updateText(this.liveError, announce ? message : "");
      this.retryButton.setAttribute("aria-label", failure?.action ? retryLabels[failure.action] : "Retry");
      this.retryButton.hidden = !canRetry;
      this.retryButton.disabled = !canRetry || loading || ending || this.messageInput.isSending
        || (active && isClientBusy(client));

      if (announce && focused && this.panel.contains(focused)
        && (focused.matches(":disabled") || focused.closest("[hidden]"))) {
        this.launcher.focus();
      }
    }

    private upgradeProperty(prop: "client"): void {
      if (Object.prototype.hasOwnProperty.call(this, prop)) {
        const value = this[prop];
        delete (this as Partial<this>)[prop];
        this[prop] = value;
      }
    }
  };
}

function createLiveRegion(document: Document, role: "status" | "alert"): HTMLDivElement {
  const region = document.createElement("div");
  region.className = "chat-live";
  region.setAttribute("role", role);
  region.setAttribute("aria-atomic", "true");
  return region;
}

function updateText(element: HTMLElement, value: string): void {
  if (element.textContent !== value) {
    element.textContent = value;
  }
}

function chatFailure(error: unknown, action?: ChatAction): ChatFailure {
  const code = error instanceof Error && "code" in error ? error.code as ChatbotErrorCode : undefined;
  const retryable = action !== undefined && (code === undefined || retryableCodes.has(code));
  if (action === "end") {
    return { action, retryable, message: "Could not confirm that the chat ended." };
  }
  const message = code !== undefined && error instanceof Error && error.message
    ? error.message
    : action === "load" ? "Could not load the chat." : "The chat request failed.";
  return { action, retryable, message };
}

const widgetConstructors = new WeakMap<CustomElementRegistry, ChatWidgetConstructor>();

/** Define the element in the target document's registry, only when needed. */
export function registerChatWidget(document = globalThis.document): ChatWidgetConstructor {
  const view = document?.defaultView;
  if (!view?.customElements) {
    throw new Error("Chat widgets require a browser document with custom elements.");
  }
  const registry = view.customElements;
  const registered = widgetConstructors.get(registry);
  if (registered) {
    return registered;
  }
  if (registry.get(tagName)) {
    throw new Error("The chatbot-widget element name is already registered in this document.");
  }
  const constructor = createWidgetConstructor(view);
  registry.define(tagName, constructor);
  widgetConstructors.set(registry, constructor);
  return constructor;
}

declare global {
  interface HTMLElementTagNameMap {
    "chatbot-widget": ChatWidget;
  }
}
