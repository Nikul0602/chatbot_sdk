import type { Chatbot } from "../client";
import {
  getClientUiOptions,
  isClientActive,
  isClientBusy,
  isValidMessageContent,
  MAX_MESSAGE_LENGTH,
} from "../client_bridge";
import { createMessageRequestId } from "../transport";

export type MessageInputChange =
  | { kind: "edit" | "sending" | "sent" }
  | { kind: "failed"; error: unknown };

export const messageInputStyles = `
  .chat-composer {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: end;
    gap: 0.5rem;
    min-inline-size: 0;
  }
  .chat-input {
    box-sizing: border-box;
    inline-size: 100%;
    min-inline-size: 0;
    padding: 0.5rem;
    font: inherit;
    resize: none;
  }
  .chat-send {
    display: inline-flex;
    align-items: center;
    gap: 0.375rem;
    padding: 0.5rem 0.75rem;
    font: inherit;
    cursor: pointer;
  }
  .chat-send:disabled { cursor: default; }
  .chat-send-spinner {
    inline-size: 0.75em;
    block-size: 0.75em;
    border: 2px solid currentColor;
    border-inline-end-color: transparent;
    border-radius: 50%;
    animation: chat-send-spin 0.8s linear infinite;
  }
  .chat-input-limit { grid-column: 1 / -1; }
  @keyframes chat-send-spin { to { transform: rotate(1turn); } }
  @media (prefers-reduced-motion: reduce) {
    .chat-send-spinner { animation: none; }
  }
`;

export class MessageInput {
  readonly form: HTMLFormElement;
  private readonly textarea: HTMLTextAreaElement;
  private readonly sendButton: HTMLButtonElement;
  private readonly spinner: HTMLSpanElement;
  private readonly limitHint: HTMLElement;
  private client: Chatbot | undefined;
  private requestId: string | undefined;
  private submission: { content: string } | undefined;

  constructor(document: Document, private readonly onChange: (change: MessageInputChange) => void) {
    this.form = document.createElement("form");
    this.form.className = "chat-composer";

    this.textarea = document.createElement("textarea");
    this.textarea.className = "chat-input";
    this.textarea.rows = 2;
    this.textarea.placeholder = "Type a message";
    this.textarea.setAttribute("aria-label", "Message");
    this.textarea.addEventListener("input", () => {
      this.requestId = undefined;
      this.refresh();
      this.onChange({ kind: "edit" });
    });
    this.textarea.addEventListener("keydown", (event) => {
      if (event.defaultPrevented || event.key !== "Enter" || event.shiftKey || event.isComposing) {
        return;
      }
      event.preventDefault();
      if (!event.repeat && !this.textarea.readOnly) {
        this.form.requestSubmit();
      }
    });

    this.sendButton = document.createElement("button");
    this.sendButton.className = "chat-send";
    this.sendButton.type = "submit";
    this.sendButton.setAttribute("aria-label", "Send message");
    this.spinner = document.createElement("span");
    this.spinner.className = "chat-send-spinner";
    this.spinner.setAttribute("aria-hidden", "true");
    this.sendButton.append(this.spinner, "Send");

    this.limitHint = document.createElement("small");
    this.limitHint.id = "chat-input-limit";
    this.limitHint.className = "chat-input-limit";
    this.limitHint.textContent = `Use ${MAX_MESSAGE_LENGTH.toLocaleString("en-US")} characters or fewer.`;
    this.form.append(this.textarea, this.sendButton, this.limitHint);
    this.form.addEventListener("submit", (event) => {
      event.preventDefault();
      void this.submit();
    });
    this.refresh();
  }

  setClient(client: Chatbot | undefined): void {
    if (this.client !== client) {
      this.client = client;
      this.clearDraft();
      this.submission = undefined;
      this.textarea.placeholder = (client && getClientUiOptions(client)?.placeholder) ?? "Type a message";
    }
    this.refresh();
  }

  get isSending(): boolean {
    return this.submission !== undefined;
  }

  retry(): void {
    this.form.requestSubmit();
  }

  focus(): void {
    this.textarea.focus();
  }

  refresh(): void {
    const client = this.client;
    const active = client !== undefined && isClientActive(client);
    if (!active) {
      this.clearDraft();
      this.submission = undefined;
    }

    const sending = this.isSending;
    const busy = sending || (active && isClientBusy(client));
    const content = this.textarea.value;
    const valid = isValidMessageContent(content);
    const showLimit = !valid && content.trim().length > 0;
    this.limitHint.hidden = !showLimit;
    if (showLimit) {
      this.textarea.setAttribute("aria-describedby", this.limitHint.id);
    } else {
      this.textarea.removeAttribute("aria-describedby");
    }
    this.form.setAttribute("aria-busy", String(busy));
    // A pending send prevents edits without taking focus away from the draft.
    this.textarea.disabled = !active;
    this.textarea.readOnly = busy;
    if (active && busy) {
      this.textarea.setAttribute("aria-disabled", "true");
    } else {
      this.textarea.removeAttribute("aria-disabled");
    }
    this.sendButton.disabled = !active || busy || !valid;
    this.spinner.hidden = !sending;
  }

  private async submit(): Promise<void> {
    this.refresh();
    const client = this.client;
    if (!this.form.isConnected || !client || this.sendButton.disabled) {
      return;
    }

    const submission = { content: this.textarea.value };
    this.submission = submission;
    if (this.sendButton.matches(":focus")) {
      this.focus();
    }
    this.refresh();
    let result: MessageInputChange = { kind: "sent" };
    try {
      this.onChange({ kind: "sending" });
      if (this.submission !== submission) {
        return;
      }
      this.requestId ??= createMessageRequestId();
      await client.send_message(submission.content, this.requestId);
      if (this.submission === submission) {
        this.clearDraft();
      }
    } catch (error) {
      result = { kind: "failed", error };
    } finally {
      if (this.submission === submission) {
        this.submission = undefined;
        this.refresh();
        this.onChange(result);
      }
    }
  }

  private clearDraft(): void {
    this.textarea.value = "";
    this.requestId = undefined;
  }
}
