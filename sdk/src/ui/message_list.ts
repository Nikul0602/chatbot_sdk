import type { Message } from "../types";

const authorLabels: Record<Message["role"], string> = {
  user: "You",
  assistant: "Assistant",
  system: "System",
};

export const messageListStyles = `
  .chat-transcript {
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    flex: 1 1 auto;
    gap: 0.625rem;
    inline-size: min(20rem, calc(100vw - 3rem));
    max-inline-size: 100%;
    min-block-size: 0;
    max-block-size: 17rem;
    overflow-y: auto;
    margin: 0;
    padding: 0.25rem;
    list-style: none;
  }
  .chat-message {
    align-self: flex-start;
    box-sizing: border-box;
    max-inline-size: 85%;
    padding: 0.5rem 0.75rem;
    border-radius: 0.75rem;
    color: #1f2937;
    background: #f1f3f5;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .chat-message[data-message-role="user"] {
    align-self: flex-end;
    color: #162a4b;
    background: #e0eaff;
  }
  .chat-message[data-message-role="system"] { align-self: center; }
  .chat-message-author { display: block; font-size: 0.75rem; font-weight: 600; }
  .chat-announcement {
    position: absolute;
    inline-size: 1px;
    block-size: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
`;

export class MessageList {
  readonly transcript: HTMLOListElement;
  readonly announcement: HTMLDivElement;
  private renderedMessages: readonly Message[] = [];

  constructor(private readonly document: Document) {
    this.transcript = document.createElement("ol");
    this.transcript.className = "chat-transcript";
    this.transcript.setAttribute("role", "list");
    this.transcript.setAttribute("aria-label", "Chat messages");

    this.announcement = document.createElement("div");
    this.announcement.className = "chat-announcement";
    this.announcement.setAttribute("aria-live", "polite");
    this.announcement.setAttribute("aria-atomic", "true");
    this.announcement.setAttribute("aria-relevant", "additions");
  }

  render(messages: readonly Message[]): void {
    // Keep existing bubbles when appending replies, and replace only the changed tail.
    let unchanged = 0;
    while (unchanged < Math.min(this.renderedMessages.length, messages.length)) {
      const previous = this.renderedMessages[unchanged]!;
      const next = messages[unchanged]!;
      if (previous.id !== next.id || previous.role !== next.role || previous.content !== next.content) {
        break;
      }
      unchanged++;
    }
    if (unchanged === messages.length && unchanged === this.renderedMessages.length) {
      return;
    }
    if (unchanged < this.renderedMessages.length) {
      this.clearAnnouncement();
    }
    while (this.transcript.children.length > unchanged) {
      this.transcript.lastElementChild?.remove();
    }

    const newBubbles = this.document.createDocumentFragment();
    for (const message of messages.slice(unchanged)) {
      const bubble = this.document.createElement("li");
      bubble.className = "chat-message";
      bubble.dataset.messageRole = message.role;

      const author = this.document.createElement("span");
      author.className = "chat-message-author";
      author.textContent = authorLabels[message.role];
      bubble.append(author, message.content);
      newBubbles.append(bubble);
    }
    this.transcript.append(newBubbles);
    this.renderedMessages = messages;
    if (messages.length > 0) {
      this.transcript.tabIndex = 0;
    } else {
      this.transcript.removeAttribute("tabindex");
    }
    this.scrollToLatest();
  }

  scrollToLatest(): void {
    this.transcript.scrollTop = this.transcript.scrollHeight;
  }

  announce(reply: Message): void {
    // Replace the text node so identical consecutive replies still add new content.
    this.announcement.replaceChildren(`${authorLabels.assistant}: ${reply.content}`);
  }

  clearAnnouncement(): void {
    this.announcement.replaceChildren();
  }
}
