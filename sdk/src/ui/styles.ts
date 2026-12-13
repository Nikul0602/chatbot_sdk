import type { ChatbotTheme } from "../types";
import { messageInputStyles } from "./message_input";
import { messageListStyles } from "./message_list";

export const widgetStyles = `
  :host {
    --chatbot-primary-color: #2563eb;
    --chatbot-background-color: #ffffff;
    --chatbot-text-color: #111827;
    --chatbot-border-radius: 16px;
    --chatbot-width: 360px;
    --chatbot-height: 560px;
    display: inline-grid;
    grid-template-columns: minmax(0, 1fr);
    max-inline-size: min(100%, calc(100vw - 2rem));
    gap: 0.5rem;
    font: 1rem system-ui, sans-serif;
    color: var(--chatbot-text-color);
  }
  :host([data-chatbot-position="bottom_left"]), :host([data-chatbot-position="bottom_right"]) {
    position: fixed;
    bottom: 1rem;
    z-index: 1000;
  }
  :host([data-chatbot-position="bottom_left"]) { left: 1rem; }
  :host([data-chatbot-position="bottom_right"]) { right: 1rem; }
  :host([data-chatbot-position="bottom_left"]) .chat-launcher { justify-self: left; }
  :host([data-chatbot-position="bottom_right"]) .chat-launcher { justify-self: right; }

  .chat-launcher { justify-self: start; padding: 0.5rem 0.75rem; font: inherit; cursor: pointer; }
  .chat-panel {
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    inline-size: var(--chatbot-width);
    max-inline-size: 100%;
    min-inline-size: 0;
    block-size: var(--chatbot-height);
    max-block-size: max(0px, calc(100vh - 5rem));
    max-block-size: max(0px, calc(100dvh - 5rem));
    overflow: auto;
    padding: 0.75rem;
    border: 1px solid;
    border-radius: var(--chatbot-border-radius);
    background-color: var(--chatbot-background-color);
  }
  .chat-title { margin: 0; font-size: 1rem; }
  .chat-welcome { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; flex: none; }
  .chat-header { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
  .chat-end, .chat-retry { font: inherit; padding: 0.25rem 0.5rem; }
  .chat-error { display: grid; justify-items: start; gap: 0.5rem; padding: 0.5rem; border: 1px solid; }
  .chat-progress:empty { position: absolute; }
  .chat-announcement, .chat-live {
    position: absolute;
    inline-size: 1px;
    block-size: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
  .chat-header, .chat-progress, .chat-error, .chat-composer { flex: none; }

  .chat-launcher, .chat-send, .chat-end, .chat-retry, .chat-input {
    color: inherit;
    background-color: var(--chatbot-background-color);
    border: 1px solid currentColor;
    border-radius: var(--chatbot-border-radius);
  }
  .chat-launcher, .chat-send {
    border-color: var(--chatbot-primary-color);
    background-color: color-mix(in srgb, var(--chatbot-primary-color) 12%, var(--chatbot-background-color));
  }
  .chat-send:disabled { opacity: 0.6; }
  .chat-input[aria-disabled="true"] {
    background-color: color-mix(in srgb, var(--chatbot-text-color) 6%, var(--chatbot-background-color));
  }
  .chat-input::placeholder { color: inherit; opacity: 1; }
  :is(button, textarea, .chat-transcript):focus-visible {
    outline: 2px solid var(--chatbot-text-color);
    outline-offset: 2px;
    box-shadow: 0 0 0 2px var(--chatbot-background-color);
  }
  @media (forced-colors: active) {
    :is(button, textarea, .chat-transcript):focus-visible { outline-color: Highlight; }
  }

  ${messageListStyles}
  ${messageInputStyles}
  :host([hidden]), .chat-panel[hidden], [hidden] { display: none; }
`;

const themeProperties = [
  ["primary_color", "--chatbot-primary-color", "color"],
  ["background_color", "--chatbot-background-color", "background-color"],
  ["text_color", "--chatbot-text-color", "color"],
  ["border_radius", "--chatbot-border-radius", "border-radius"],
  ["width", "--chatbot-width", "inline-size"],
  ["height", "--chatbot-height", "block-size"],
] as const;

export function applyWidgetTheme(host: HTMLElement, overrides: HTMLStyleElement, theme?: ChatbotTheme): void {
  // This rule belongs to this widget, so updating it leaves the host page's styles intact.
  const rule = overrides.sheet?.cssRules[0] as CSSStyleRule | undefined;
  if (rule) {
    for (const [key, variable, property] of themeProperties) {
      const value = theme?.[key];
      if (typeof value === "string" && CSS.supports(property, value)) {
        rule.style.setProperty(variable, value);
      } else {
        rule.style.removeProperty(variable);
      }
    }
  }

  const position = theme?.position;
  if (position === "bottom_left" || position === "bottom_right") {
    host.dataset.chatbotPosition = position;
  } else {
    delete host.dataset.chatbotPosition;
  }
}
