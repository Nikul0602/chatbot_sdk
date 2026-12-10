import type { Chatbot } from "../client";
import { subscribeToClientMessages } from "../client_bridge";
import { MessageList, messageListStyles } from "./message_list";

const tagName = "chatbot-widget";

export class ChatWidget extends HTMLElement {
  static observedAttributes = ["hidden"];

  private readonly launcher: HTMLButtonElement;
  private readonly panel: HTMLElement;
  private readonly messageList: MessageList;
  private readonly initializing = new WeakSet<Chatbot>();
  private attachedClient: Chatbot | undefined;
  private unsubscribeMessages: (() => void) | undefined;

  constructor() {
    super();
    const shadow = this.attachShadow({ mode: "open" });
    const document = this.ownerDocument;
    const styles = document.createElement("style");
    styles.textContent = `
      :host { display: inline-grid; grid-template-columns: minmax(0, 1fr); max-inline-size: 100%; gap: 0.5rem; font: 1rem system-ui, sans-serif; }
      .chat-launcher { justify-self: start; padding: 0.5rem 0.75rem; font: inherit; cursor: pointer; }
      .chat-panel {
        box-sizing: border-box;
        display: flex;
        flex-direction: column;
        gap: 0.75rem;
        min-inline-size: 0;
        max-inline-size: 100%;
        min-block-size: 6rem;
        padding: 0.75rem;
        border: 1px solid;
      }
      .chat-title { margin: 0; font-size: 1rem; }
      ${messageListStyles}
      :host([hidden]), .chat-panel[hidden], [hidden] { display: none; }
    `;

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
    this.messageList = new MessageList(document);
    this.panel.append(title, this.messageList.transcript, this.messageList.announcement);

    this.setOpen(false);
    shadow.append(styles, this.launcher, this.panel);
    this.upgradeProperty("client");
  }

  get client(): Chatbot | undefined {
    return this.attachedClient;
  }

  set client(client: Chatbot | undefined) {
    if (this.attachedClient !== client) {
      this.attachedClient = client;
      this.bindMessages(this.isConnected ? client : undefined);
      this.initializeOpenClient();
    }
  }

  connectedCallback(): void {
    this.bindMessages(this.attachedClient);
    this.initializeOpenClient();
  }

  disconnectedCallback(): void {
    this.bindMessages(undefined);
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
  }

  private bindMessages(client: Chatbot | undefined): void {
    this.unsubscribeMessages?.();
    this.messageList.clearAnnouncement();
    this.messageList.render(client?.messages ?? []);
    this.unsubscribeMessages = client ? subscribeToClientMessages(client, {
      render: (messages) => this.messageList.render(messages),
      announce: (reply) => {
        if (!this.panel.hidden && !this.hidden) {
          this.messageList.announce(reply);
        }
      },
    }) : undefined;
  }

  private setOpen(open: boolean): void {
    this.panel.hidden = !open;
    this.launcher.setAttribute("aria-expanded", String(open));
    this.launcher.textContent = open ? "Close chat" : "Open chat";
    if (open) {
      this.messageList.scrollToLatest();
    } else {
      this.messageList.clearAnnouncement();
    }
    this.initializeOpenClient();
  }

  private initializeOpenClient(): void {
    const client = this.attachedClient;
    if (!this.isConnected || this.panel.hidden || !client || this.initializing.has(client)) {
      return;
    }

    this.initializing.add(client);
    void client.initialize().catch(() => {
      // The client reports failures through its error event. Reopening can retry.
    }).finally(() => {
      this.initializing.delete(client);
    });
  }

  private upgradeProperty(prop: "client"): void {
    if (Object.prototype.hasOwnProperty.call(this, prop)) {
      const value = this[prop];
      delete (this as Partial<this>)[prop];
      this[prop] = value;
    }
  }
}

/** Register `<chatbot-widget>` idempotently for custom element use. */
export function registerChatWidget(): void {
  if (!customElements.get(tagName)) {
    customElements.define(tagName, ChatWidget);
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "chatbot-widget": ChatWidget;
  }
}
