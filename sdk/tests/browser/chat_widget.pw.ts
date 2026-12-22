import { expect, test as base, type Page } from "@playwright/test";
import { build } from "tsup";

import type { ChatbotTheme, Message } from "../../src/types";
import type { ChatWidget } from "../../src/ui/chat_widget";

declare global {
  interface Window {
    widgetFixture: typeof import("./fixtures/chat_widget");
  }
}

const origin = "http://widget.test";

const test = base.extend<object, { widgetBundlePath: string }>({
  widgetBundlePath: [async ({}, use, workerInfo) => {
    const outDir = `${workerInfo.project.outputDir}/bundle-worker-${workerInfo.workerIndex}`;
    await build({
      config: false,
      entry: { widget: "tests/browser/fixtures/chat_widget.ts" },
      outDir,
      outExtension: () => ({ js: ".js" }),
      format: ["iife"],
      platform: "browser",
      globalName: "widgetFixture",
      silent: true,
    });
    await use(`${outDir}/widget.js`);
  }, { scope: "worker" }],
});

function testToken(botId: string, extraClaims: Record<string, string> = {}): string {
  const claims = btoa(JSON.stringify({
    bot_id: botId,
    session_kind: "anonymous",
    exp: Math.floor(Date.now() / 1000) + 900,
    ...extraClaims,
  }));
  return `header.${claims.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "")}.signature`;
}

const fixtureMessage = {
  id: "fixture-message", role: "assistant", content: "Hello", created_at: "2026-12-10T00:00:00Z",
} satisfies Message;

interface MessageRequest {
  content: string;
  request_id: string;
}

async function mockConversationRoutes(
  page: Page,
  botId: string,
  history: Message[] = [fixtureMessage],
  onSend?: (message: MessageRequest) => void | number | Promise<void | number>,
): Promise<string[]> {
  const calls: string[] = [];
  let sendCount = 0;
  await page.route(`${origin}/api/v1/**`, async route => {
    const request = route.request();
    const operation = `${request.method()} ${new URL(request.url()).pathname}`;
    calls.push(operation);
    if (operation === "POST /api/v1/conversations") {
      return route.fulfill({ status: 201, json: { conversation_id: "fixture-conversation", bot_id: botId } });
    }
    if (operation === "GET /api/v1/conversations/fixture-conversation/messages") {
      return route.fulfill({ json: history });
    }
    if (operation === "POST /api/v1/conversations/fixture-conversation/messages") {
      const message = request.postDataJSON() as MessageRequest;
      const number = ++sendCount;
      const status = await onSend?.(message);
      if (status !== undefined) {
        return route.fulfill({ status, json: { error: { code: "AI_PROVIDER_ERROR", message: "Temporary failure" } } });
      }
      return route.fulfill({ json: {
        user_message: { ...fixtureMessage, id: `user-${number}`, role: "user", content: message.content },
        assistant_message: { ...fixtureMessage, id: `assistant-${number}`, content: "New reply" },
      } });
    }
    if (operation === "DELETE /api/v1/auth/session") {
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ status: 500 });
  });
  return calls;
}

test.beforeEach(async ({ page, widgetBundlePath }) => {
  await page.route(`${origin}/`, route => route.fulfill({
    contentType: "text/html",
    body: "<!doctype html><title>Widget shell test</title><main></main>",
  }));
  await page.goto(origin);
  await page.addScriptTag({ path: widgetBundlePath });
  await page.evaluate(() => {
    window.widgetFixture.registerChatWidget();
    document.querySelector("main")!.append(document.createElement("chatbot-widget"));
  });
});

test("registers the custom element once and toggles a Shadow DOM panel", async ({ page }) => {
  const widget = page.locator("chatbot-widget");
  expect(await widget.evaluate(element => {
    const { registerChatWidget } = window.widgetFixture;
    const constructor = registerChatWidget();
    return constructor === registerChatWidget() && element instanceof constructor
      && Boolean(element.shadowRoot?.querySelector("button"));
  })).toBe(true);

  const launcher = widget.getByRole("button", { name: "Open chat" });
  const panel = widget.locator("#chat-panel");
  await expect(launcher).toHaveClass("chat-launcher");
  await expect(panel).toHaveClass("chat-panel");
  await expect(panel).toBeHidden();
  await expect(launcher).toHaveAttribute("aria-controls", "chat-panel");
  await expect(launcher).toHaveAttribute("aria-expanded", "false");

  await launcher.press("Enter");
  await expect(widget.getByRole("region", { name: "Chat" })).toBeVisible();
  expect(await panel.evaluate(element => getComputedStyle(element).display)).toBe("flex");
  const close = widget.getByRole("button", { name: "Close chat" });
  await expect(close).toHaveAttribute("aria-expanded", "true");
  await close.click();
  await expect(panel).toBeHidden();
  await expect(launcher).toHaveAttribute("aria-expanded", "false");
});

test("hides the widget when the host hidden attribute is set", async ({ page }) => {
  const widget = page.locator("chatbot-widget");
  await expect(widget).toBeVisible();
  await widget.evaluate((element: ChatWidget) => { element.hidden = true; });
  await expect(widget).toBeHidden();
  await widget.evaluate((element: ChatWidget) => { element.hidden = false; });
  await expect(widget).toBeVisible();
});

test("opening an assigned Chatbot loads history and collapsing preserves its conversation", async ({ page }) => {
  const botId = "fixture-bot";
  const calls = await mockConversationRoutes(page, botId);

  const widget = page.locator("chatbot-widget");
  await widget.evaluate((element: ChatWidget, { botId, token }) => {
    element.client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: botId, token });
  }, { botId, token: testToken(botId) });
  expect(calls).toEqual([]);

  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect.poll(() => widget.evaluate((element: ChatWidget) => element.client?.messages[0]?.content)).toBe("Hello");
  await widget.getByRole("button", { name: "Close chat" }).click();
  await widget.getByRole("button", { name: "Open chat" }).click();
  expect(await widget.evaluate((element: ChatWidget) => element.client?.conversation_id)).toBe("fixture-conversation");
  expect(calls).toEqual([
    "POST /api/v1/conversations",
    "GET /api/v1/conversations/fixture-conversation/messages",
  ]);
});

test("preserves a client assigned before custom element registration", async ({ page, widgetBundlePath }) => {
  const botId = "fixture-bot";
  const calls = await mockConversationRoutes(page, botId);
  await page.goto(origin);
  await page.addScriptTag({ path: widgetBundlePath });

  const registeredBeforeAssign = await page.evaluate(({ botId, token }) => {
    const registered = Boolean(customElements.get("chatbot-widget"));
    const element = document.createElement("chatbot-widget") as ChatWidget;
    element.client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: botId, token });
    document.querySelector("main")!.append(element);
    window.widgetFixture.registerChatWidget();
    return registered;
  }, { botId, token: testToken(botId) });

  expect(registeredBeforeAssign).toBe(false);
  const widget = page.locator("chatbot-widget");
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect.poll(() => widget.evaluate((element: ChatWidget) => element.client?.messages[0]?.content)).toBe("Hello");
  expect(calls).toEqual([
    "POST /api/v1/conversations",
    "GET /api/v1/conversations/fixture-conversation/messages",
  ]);
});

test("accepts a client after opening and coalesces repeated opens while initialization is pending", async ({ page }) => {
  const widget = page.locator("chatbot-widget");
  await widget.getByRole("button", { name: "Open chat" }).click();
  const initCalls = await widget.evaluate((element: ChatWidget, token) => {
    const client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: "fixture-bot", token });
    let calls = 0;
    client.initialize = () => {
      calls += 1;
      return Promise.resolve();
    };
    element.client = client;
    const launcher = element.shadowRoot!.querySelector("button")!;
    launcher.click();
    launcher.click();
    return calls;
  }, testToken("fixture-bot"));
  expect(initCalls).toBe(1);
});

test("handles a failed initialization and can retry when reopened", async ({ page }) => {
  const unhandled: Error[] = [];
  page.on("pageerror", error => unhandled.push(error));
  const widget = page.locator("chatbot-widget");
  await widget.evaluate((element: ChatWidget, token) => {
    const client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: "fixture-bot", token });
    let calls = 0;
    client.initialize = async () => {
      calls += 1;
      element.dataset.attempts = String(calls);
      if (calls === 1) {
        throw new Error("Temporary initialization failure");
      }
    };
    element.client = client;
  }, testToken("fixture-bot"));

  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(widget).toHaveAttribute("data-attempts", "1");
  await widget.getByRole("button", { name: "Close chat" }).click();
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(widget).toHaveAttribute("data-attempts", "2");
  expect(unhandled).toEqual([]);
});

test("renders author bubbles as text and announces only new assistant replies", async ({ page }) => {
  const botId = "fixture-bot";
  const literalContent = "First line\n<strong>Plain text</strong>";
  await mockConversationRoutes(page, botId, [
    { ...fixtureMessage, id: "old-user", role: "user", content: literalContent },
    { ...fixtureMessage, id: "old-reply", content: "Saved reply" },
  ]);
  const widget = page.locator("chatbot-widget");
  await widget.evaluate((element: ChatWidget, { botId, token }) => {
    element.client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: botId, token });
  }, { botId, token: testToken(botId) });
  await widget.getByRole("button", { name: "Open chat" }).click();

  const list = widget.getByRole("list", { name: "Chat messages" });
  const bubbles = list.getByRole("listitem");
  const live = widget.locator('[aria-live="polite"]');
  await expect(bubbles).toHaveCount(2);
  await expect(bubbles.nth(0)).toContainText(literalContent);
  await expect(bubbles.nth(0).locator("strong")).toHaveCount(0);
  const alignment = await list.evaluate(element => {
    const transcript = element.getBoundingClientRect();
    const user = element.children[0]!.getBoundingClientRect();
    const assistant = element.children[1]!.getBoundingClientRect();
    return {
      userRight: transcript.right - user.right < user.left - transcript.left,
      assistantLeft: assistant.left - transcript.left < transcript.right - assistant.right,
    };
  });
  expect(alignment).toEqual({ userRight: true, assistantLeft: true });
  await expect(bubbles.nth(0)).toContainText("You");
  await expect(bubbles.nth(1)).toContainText("Assistant");
  await expect(live).toBeEmpty();

  await widget.evaluate((element: ChatWidget) => element.client!.send_message("New question"));
  await expect(bubbles).toHaveCount(4);
  await expect(bubbles.nth(2)).toContainText("New question");
  await expect(bubbles.nth(3)).toContainText("New reply");
  await expect(live).toHaveText("Assistant: New reply");

  const hasNewAnnouncement = await widget.evaluate(async (element: ChatWidget) => {
    const live = element.shadowRoot!.querySelector('[aria-live="polite"]')!;
    const priorAnnouncement = live.firstChild;
    await element.client!.send_message("Second question");
    return priorAnnouncement !== null && live.firstChild !== priorAnnouncement;
  });
  expect(hasNewAnnouncement).toBe(true);
  await expect(bubbles).toHaveCount(6);
  await expect(live).toHaveText("Assistant: New reply");
});

test("scrolls overflowing history and new messages, including after reopening", async ({ page }) => {
  const botId = "fixture-bot";
  const history = Array.from({ length: 24 }, (_, index) => ({
    ...fixtureMessage, id: `history-${index}`, content: `Earlier message ${index}`,
  }));
  await mockConversationRoutes(page, botId, history);
  const widget = page.locator("chatbot-widget");
  await widget.evaluate((element: ChatWidget, { botId, token }) => {
    element.client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: botId, token });
  }, { botId, token: testToken(botId) });
  const launcher = widget.getByRole("button", { name: "Open chat" });
  await launcher.click();

  const list = widget.getByRole("list", { name: "Chat messages" });
  const scrolledToBottom = () => list.evaluate(element => {
    const distance = element.scrollHeight - element.clientHeight;
    return distance > 0 && Math.abs(distance - element.scrollTop) <= 1;
  });
  await expect(list.getByRole("listitem")).toHaveCount(history.length);
  await expect.poll(scrolledToBottom).toBe(true);
  await list.evaluate(element => { element.scrollTop = 0; });
  await widget.evaluate((element: ChatWidget) => element.client!.send_message("Scroll to this question"));
  await expect.poll(scrolledToBottom).toBe(true);

  await widget.getByRole("button", { name: "Close chat" }).click();
  await widget.evaluate((element: ChatWidget) => element.client!.send_message("While closed"));
  await launcher.click();
  await expect(list.getByRole("listitem")).toHaveCount(history.length + 4);
  await expect.poll(scrolledToBottom).toBe(true);
  await expect(widget.locator('[aria-live="polite"]')).toBeEmpty();
});

test("clears history on reset and end, and releases the old client when detached", async ({ page }) => {
  const botId = "fixture-bot";
  const calls = await mockConversationRoutes(page, botId);
  const widget = page.locator("chatbot-widget");
  const list = widget.getByRole("list", { name: "Chat messages" });
  const bubbles = widget.getByRole("listitem");
  await widget.evaluate((element: ChatWidget, { botId, token }) => {
    element.client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: botId, token });
  }, { botId, token: testToken(botId) });
  await widget.getByRole("button", { name: "Open chat" }).click();

  await expect(bubbles).toHaveCount(1);
  await expect(list).toHaveAttribute("tabindex", "0");
  await widget.evaluate((element: ChatWidget) => element.client!.clear_conversation());
  await expect(bubbles).toHaveCount(0);
  await expect(list).not.toHaveAttribute("tabindex", /.*/);
  await widget.evaluate((element: ChatWidget) => element.client!.send_message("New conversation"));
  await expect(bubbles).toHaveCount(2);
  await expect(list).toHaveAttribute("tabindex", "0");

  const detachedBubbleCount = await widget.evaluate(async (element: ChatWidget) => {
    element.remove();
    await element.client!.send_message("While disconnected");
    const bubbleCount = element.shadowRoot!.querySelectorAll("li").length;
    document.querySelector("main")!.append(element);
    return bubbleCount;
  });
  expect(detachedBubbleCount).toBe(2); // Detached transcript receives no updates.
  await expect(bubbles).toHaveCount(4);
  await expect(widget.locator('[aria-live="polite"]')).toBeEmpty();

  await widget.evaluate((element: ChatWidget) => element.client!.end_session());
  await expect(bubbles).toHaveCount(0);
  await expect(list).not.toHaveAttribute("tabindex", /.*/);
  await expect(widget.getByRole("textbox", { name: "Message" })).toBeDisabled();
  expect(calls).toContain("DELETE /api/v1/auth/session");
});

test("stops displaying or announcing replies when the client is removed during a send", async ({ page }) => {
  const botId = "fixture-bot";
  await mockConversationRoutes(page, botId);
  const widget = page.locator("chatbot-widget");
  await widget.evaluate((element: ChatWidget, { botId, token }) => {
    const previous = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: botId, token });
    previous.on("message", (message) => {
      if (message.role === "assistant") {
        element.client = undefined;
      }
    });
    element.client = previous;
  }, { botId, token: testToken(botId) });
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(widget.getByRole("listitem")).toHaveCount(1);

  await widget.evaluate((element: ChatWidget) => element.client!.send_message("Departing visitor"));
  await expect(widget.getByRole("listitem")).toHaveCount(0);
  await expect(widget.locator('[aria-live="polite"]')).toBeEmpty();
});

test("scrolls to messages received while the host hidden attribute is set", async ({ page }) => {
  const botId = "fixture-bot";
  const history = Array.from({ length: 24 }, (_, index) => ({
    ...fixtureMessage, id: `history-${index}`, content: `Earlier message ${index}`,
  }));
  await mockConversationRoutes(page, botId, history);
  const widget = page.locator("chatbot-widget");
  await widget.evaluate((element: ChatWidget, { botId, token }) => {
    element.client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: botId, token });
  }, { botId, token: testToken(botId) });
  await widget.getByRole("button", { name: "Open chat" }).click();

  const list = widget.getByRole("list", { name: "Chat messages" });
  const scrolledToBottom = () => list.evaluate(element => {
    const distance = element.scrollHeight - element.clientHeight;
    return distance > 0 && Math.abs(distance - element.scrollTop) <= 1;
  });
  await expect(list.getByRole("listitem")).toHaveCount(history.length);
  await expect.poll(scrolledToBottom).toBe(true);

  await widget.evaluate((element: ChatWidget) => { element.hidden = true; });
  await expect(widget).toBeHidden();
  await widget.evaluate((element: ChatWidget) => element.client!.send_message("While host hidden"));
  await widget.evaluate((element: ChatWidget) => { element.hidden = false; });
  await expect(widget).toBeVisible();
  await expect(list.getByRole("listitem")).toHaveCount(history.length + 2);
  await expect.poll(scrolledToBottom).toBe(true);
  await expect(widget.locator('[aria-live="polite"]')).toBeEmpty();
});

test("renders system messages centered and wraps long tokens inside narrow containers", async ({ page }) => {
  const botId = "fixture-bot";
  const longToken = "x".repeat(80);
  await mockConversationRoutes(page, botId, [
    { ...fixtureMessage, id: "sys-1", role: "system", content: "System notice" },
    { ...fixtureMessage, id: "user-1", role: "user", content: longToken },
  ]);
  await page.evaluate(() => {
    const main = document.querySelector("main")!;
    main.style.inlineSize = "220px";
  });
  const widget = page.locator("chatbot-widget");
  const list = widget.getByRole("list", { name: "Chat messages" });
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(list).not.toHaveAttribute("tabindex", /.*/);
  await widget.evaluate((element: ChatWidget, { botId, token }) => {
    element.client = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: botId, token });
  }, { botId, token: testToken(botId) });

  const bubbles = list.getByRole("listitem");
  await expect(bubbles).toHaveCount(2);
  await expect(list).toHaveAttribute("tabindex", "0");
  await expect(bubbles.nth(0)).toContainText("System");
  await expect(bubbles.nth(1)).toContainText(longToken);

  const layout = await list.evaluate(element => {
    const main = document.querySelector("main")!;
    const widgetHost = main.querySelector("chatbot-widget")!;
    const transcript = element.getBoundingClientRect();
    const systemBubble = element.children[0]!.getBoundingClientRect();
    const systemCenter = (systemBubble.left + systemBubble.right) / 2;
    const transcriptCenter = (transcript.left + transcript.right) / 2;
    return {
      systemCentered: Math.abs(systemCenter - transcriptCenter) <= 1,
      widgetFitsParent: widgetHost.getBoundingClientRect().width <= main.clientWidth,
      noTranscriptOverflow: element.scrollWidth <= element.clientWidth,
      noContainerOverflow: main.scrollWidth <= main.clientWidth,
    };
  });
  expect(layout).toEqual({
    systemCentered: true,
    widgetFitsParent: true,
    noTranscriptOverflow: true,
    noContainerOverflow: true,
  });
});

async function attachComposerClient(page: Page, placeholder?: string, theme?: ChatbotTheme): Promise<void> {
  const botId = "fixture-bot";
  await page.locator("chatbot-widget").evaluate((element: ChatWidget, options) => {
    element.client = new window.widgetFixture.Chatbot({ endpoint: location.origin, ...options });
  }, { bot_id: botId, token: testToken(botId), placeholder, theme });
}

test("composer validates the draft and sends with Enter or the Send button", async ({ page }) => {
  const sent: MessageRequest[] = [];
  await mockConversationRoutes(page, "fixture-bot", [], message => { sent.push(message); });
  const widget = page.locator("chatbot-widget");
  await widget.getByRole("button", { name: "Open chat" }).click();
  const input = widget.getByRole("textbox", { name: "Message" });
  const send = widget.getByRole("button", { name: "Send" });
  await expect(input).toBeDisabled();
  await attachComposerClient(page, "Ask a question");
  await expect(input).toBeEnabled();
  await expect(input).toHaveAttribute("placeholder", "Ask a question");
  await expect(send).toBeDisabled();
  await input.fill(" \t");
  await input.press("Enter");
  await expect(send).toBeDisabled();

  await input.fill("😀".repeat(4001));
  await expect(send).toBeDisabled();
  await expect(widget.getByText("Use 4,000 characters or fewer.")).toBeVisible();
  await input.fill("😀".repeat(4000));
  await expect(send).toBeEnabled();

  await input.fill("First line");
  await input.press("Shift+Enter");
  await input.press("E");
  await expect(input).toHaveValue("First line\nE");
  const compositionEnterAllowed = await input.evaluate(element => element.dispatchEvent(
    new KeyboardEvent("keydown", { key: "Enter", isComposing: true, cancelable: true, bubbles: true }),
  ));
  expect(compositionEnterAllowed).toBe(true);
  await expect(input).toHaveValue("First line\nE");
  await input.press("Enter");
  await expect(widget.getByRole("listitem")).toHaveCount(2);
  await expect(input).toHaveValue("");
  await expect(send).toBeDisabled();

  await input.fill("Second message");
  await send.click();
  await expect(widget.getByRole("listitem")).toHaveCount(4);
  await expect(input).toHaveValue("");
  expect(sent.map(({ content }) => content)).toEqual(["First line\nE", "Second message"]);
  expect(sent[0]!.request_id).not.toBe(sent[1]!.request_id);
});

test("composer disables both controls and shows a spinner while a send is pending", async ({ page }) => {
  let releaseSend!: () => void;
  const paused = new Promise<void>(resolve => { releaseSend = resolve; });
  const sent: MessageRequest[] = [];
  await mockConversationRoutes(page, "fixture-bot", [], async message => {
    sent.push(message);
    await paused;
  });
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  await widget.getByRole("button", { name: "Open chat" }).click();
  const input = widget.getByRole("textbox", { name: "Message" });
  const send = widget.getByRole("button", { name: "Send" });
  const form = widget.locator(".chat-composer");
  const spinner = widget.locator(".chat-send-spinner");

  try {
    await input.fill("Wait for a reply");
    await send.click();
    await expect.poll(() => sent.length).toBe(1);
    await expect(input).toBeDisabled();
    await expect(send).toBeDisabled();
    await widget.evaluate(element => document.body.append(element));
    await expect(input).toHaveValue("Wait for a reply");
    await expect(spinner).toBeVisible();
    await expect(widget.getByRole("status")).toHaveText("Sending message…");
    await expect(form).toHaveAttribute("aria-busy", "true");
    await form.evaluate((element: HTMLFormElement) => element.requestSubmit());
  } finally {
    releaseSend();
  }

  await expect(widget.getByRole("listitem")).toHaveCount(2);
  await expect(input).toBeEnabled();
  await expect(input).toHaveValue("");
  await expect(send).toBeDisabled();
  await expect(spinner).toBeHidden();
  await expect(widget.getByRole("status")).toBeEmpty();
  await expect(form).toHaveAttribute("aria-busy", "false");
  expect(sent).toHaveLength(1);
});

test("widget shows a send error and retries the preserved draft with the same request ID", async ({ page }) => {
  const sent: MessageRequest[] = [];
  await mockConversationRoutes(page, "fixture-bot", [], message => {
    sent.push(message);
    return sent.length === 1 || sent.length === 3 ? 502 : undefined;
  });
  const unhandled: Error[] = [];
  page.on("pageerror", error => unhandled.push(error));
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  await widget.evaluate((element: ChatWidget) => {
    let errors = 0;
    element.client!.on("error", error => {
      element.dataset.lastError = error.code;
      element.dataset.errorCount = String(++errors);
    });
  });
  await widget.getByRole("button", { name: "Open chat" }).click();
  const input = widget.getByRole("textbox", { name: "Message" });
  const send = widget.getByRole("button", { name: "Send" });

  await input.fill("Keep this draft");
  await send.click();
  await expect.poll(() => sent.length).toBe(1);
  await expect(input).toBeEnabled();
  await expect(input).toHaveValue("Keep this draft");
  await expect(widget.locator(".chat-send-spinner")).toBeHidden();
  await expect(widget.getByRole("listitem")).toHaveCount(0);
  const retry = widget.getByRole("button", { name: "Retry" });
  await expect(widget.getByRole("alert")).toHaveText("Temporary failure");
  await expect(widget).toHaveAttribute("data-last-error", "AI_PROVIDER_ERROR");
  await expect(widget).toHaveAttribute("data-error-count", "1");
  await widget.evaluate(element => document.body.append(element));
  await expect(input).toHaveValue("Keep this draft");
  await expect(retry).toBeEnabled();
  await retry.click();

  await expect(widget.getByRole("listitem")).toHaveCount(2);
  await expect(input).toHaveValue("");
  await expect(widget.getByRole("alert")).toBeEmpty();
  await expect(widget.locator(".chat-error")).toBeHidden();
  expect(sent).toHaveLength(2);
  expect(sent[1]).toEqual(sent[0]);

  await input.fill("Another draft");
  await send.click();
  await expect(retry).toBeEnabled();
  await input.fill("Edited draft");
  await expect(retry).toBeHidden();
  await send.click();
  await expect(widget.getByRole("listitem")).toHaveCount(4);
  expect(sent[3]?.content).toBe("Edited draft");
  expect(sent[3]?.request_id).not.toBe(sent[2]?.request_id);
  expect(unhandled).toEqual([]);
});

test("error banner shows on network failure and retries with the same request ID", async ({ page }) => {
  const sent: MessageRequest[] = [];
  await mockConversationRoutes(page, "fixture-bot", [], message => {
    sent.push(message);
  });
  let abortedRequestId: string | undefined;
  await page.route(`${origin}/api/v1/conversations/fixture-conversation/messages`, async route => {
    if (route.request().method() !== "POST" || abortedRequestId !== undefined) {
      return route.fallback();
    }
    abortedRequestId = (route.request().postDataJSON() as MessageRequest).request_id;
    return route.abort("failed");
  });
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  await widget.evaluate((element: ChatWidget) => {
    element.client!.on("error", error => {
      element.dataset.lastError = error.code;
    });
  });
  await widget.getByRole("button", { name: "Open chat" }).click();
  const input = widget.getByRole("textbox", { name: "Message" });
  const send = widget.getByRole("button", { name: "Send" });

  await input.fill("Offline draft");
  await send.click();
  await expect(widget.getByRole("alert")).toHaveText("The network request failed.");
  await expect(widget.locator(".chat-error")).toBeVisible();
  await expect(widget).toHaveAttribute("data-last-error", "NETWORK_ERROR");
  await expect(input).toHaveValue("Offline draft");
  await expect(input).toBeEnabled();
  await expect(widget.getByRole("listitem")).toHaveCount(0);

  await widget.getByRole("button", { name: "Retry sending message" }).click();
  await expect(widget.getByRole("listitem")).toHaveCount(2);
  await expect(widget.getByRole("alert")).toBeEmpty();
  await expect(widget.locator(".chat-error")).toBeHidden();
  await expect(input).toHaveValue("");
  expect(sent).toHaveLength(1);
  expect(sent[0]?.content).toBe("Offline draft");
  expect(sent[0]?.request_id).toBe(abortedRequestId);
});

test("composer keeps the replacement client's draft when an old send finishes", async ({ page }) => {
  let releaseSend!: () => void;
  const paused = new Promise<void>(resolve => { releaseSend = resolve; });
  await mockConversationRoutes(page, "fixture-bot", [], () => paused);
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  await widget.getByRole("button", { name: "Open chat" }).click();
  const input = widget.getByRole("textbox", { name: "Message" });
  const spinner = widget.locator(".chat-send-spinner");
  await input.fill("Old draft");
  // Wait for the old client's operation to finish in the browser, not just at the network layer.
  await widget.evaluate((element: ChatWidget) => {
    element.client!.on("message", message => {
      if (message.role === "assistant") {
        setTimeout(() => { element.dataset.oldSendFinished = "true"; }, 0);
      }
    });
  });
  try {
    await input.press("Enter");
    await expect(spinner).toBeVisible();
    await attachComposerClient(page);
    await expect(input).toBeEnabled();
    await expect(input).toHaveValue("");
    await expect(spinner).toBeHidden();
    await input.fill("New draft");
  } finally {
    releaseSend();
  }
  await expect(widget).toHaveAttribute("data-old-send-finished", "true");
  await expect(input).toHaveValue("New draft");
  await expect(widget.getByRole("listitem")).toHaveCount(0);
});

test("widget shows progress while loading and retries history in the open panel", async ({ page }) => {
  await mockConversationRoutes(page, "fixture-bot");
  let releaseHistory!: () => void;
  const paused = new Promise<void>(resolve => { releaseHistory = resolve; });
  let loads = 0;
  await page.route(`${origin}/api/v1/conversations/fixture-conversation/messages`, async route => {
    if (route.request().method() !== "GET" || ++loads !== 1) {
      return route.fallback();
    }
    await paused;
    return route.fulfill({ status: 503, json: { error: { code: "SERVER_ERROR", message: "History unavailable" } } });
  });
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  await widget.getByRole("button", { name: "Open chat" }).click();
  const status = widget.getByRole("status");
  try {
    await expect(status).toHaveText("Loading chat…");
    await expect(widget.getByRole("textbox", { name: "Message" })).toBeDisabled();
  } finally {
    releaseHistory();
  }

  await expect(widget.getByRole("alert")).toHaveText("History unavailable");
  await expect(status).toBeEmpty();
  await widget.getByRole("button", { name: "Retry" }).click();
  await expect(widget.getByRole("listitem")).toHaveCount(1);
  await expect(widget.getByRole("alert")).toBeEmpty();
  await expect(widget.locator(".chat-error")).toBeHidden();
  await expect(widget.getByRole("textbox", { name: "Message" })).toBeEnabled();
  expect(loads).toBe(2);
});

test("the open widget reports a host-initiated history load and keeps the busy input focused", async ({ page }) => {
  await mockConversationRoutes(page, "fixture-bot");
  let releaseHistory!: () => void;
  const paused = new Promise<void>(resolve => { releaseHistory = resolve; });
  await page.route(`${origin}/api/v1/conversations/fixture-conversation/messages`, async route => {
    if (route.request().method() !== "GET") {
      return route.fallback();
    }
    await paused;
    return route.fallback();
  });
  await page.route(`${origin}/api/v1/conversations/fixture-conversation/messages`, async route => {
    await route.fulfill({ status: 503, json: { error: { code: "SERVER_ERROR", message: "History unavailable" } } });
  }, { times: 1 });
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  await widget.getByRole("button", { name: "Open chat" }).click();
  const input = widget.getByRole("textbox", { name: "Message" });
  const status = widget.getByRole("status");
  const alert = widget.getByRole("alert");
  const inputBackground = () => input.evaluate(element => getComputedStyle(element).backgroundColor);

  await expect(alert).toHaveText("History unavailable");
  await expect(input).toBeEditable();
  await input.focus();
  const idleBackground = await inputBackground();

  try {
    await widget.evaluate((element: ChatWidget) => { void element.client!.initialize(); });
    await expect(status).toHaveText("Loading chat…");
    await expect(widget.locator(".chat-progress")).toHaveText("Loading chat…");
    await expect(alert).toBeEmpty();
    await expect(input).toHaveJSProperty("readOnly", true);
    await expect(input).toHaveAttribute("aria-disabled", "true");
    await expect(input).toBeFocused();
    await expect(input).toHaveCSS("opacity", "1");
    await expect.poll(inputBackground).not.toBe(idleBackground);
  } finally {
    releaseHistory();
  }

  await expect(widget.getByRole("listitem")).toHaveCount(1);
  await expect(status).toBeEmpty();
  await expect(input).toBeEditable();
  await expect(input).toBeFocused();
  await expect(input).toHaveCSS("background-color", idleBackground);
});

test("widget collapse keeps the anonymous session and End chat can retry revocation during a send", async ({ page }) => {
  let releaseReply!: () => void;
  const replyPaused = new Promise<void>(resolve => { releaseReply = resolve; });
  let sends = 0;
  const calls = await mockConversationRoutes(page, "fixture-bot", [fixtureMessage], async () => {
    sends++;
    await replyPaused;
  });
  let releaseEnd!: () => void;
  const endPaused = new Promise<void>(resolve => { releaseEnd = resolve; });
  const endTokens: string[] = [];
  await page.route(`${origin}/api/v1/auth/session`, async route => {
    endTokens.push(route.request().headers()["authorization"]!);
    if (endTokens.length === 1) {
      await endPaused;
      return route.fulfill({ status: 503 });
    }
    return route.fulfill({ status: 204 });
  });
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  const input = widget.getByRole("textbox", { name: "Message" });
  const bubbles = widget.getByRole("listitem");
  const end = widget.getByRole("button", { name: "End chat" });
  const status = widget.getByRole("status");
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(bubbles).toHaveCount(1);
  await widget.getByRole("button", { name: "Close chat" }).click();
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(bubbles).toHaveCount(1);
  expect(endTokens).toEqual([]);
  await widget.evaluate((element: ChatWidget) => {
    const client = element.client!;
    const send = client.send_message.bind(client);
    client.send_message = (content, requestId) => send(content, requestId).finally(() => {
      element.dataset.sendSettled = "true";
    });
    const initialize = client.initialize.bind(client);
    client.initialize = () => initialize().finally(() => {
      element.dataset.loadSettled = "true";
    });
  });

  try {
    await input.fill("Reply will arrive late");
    await input.press("Enter");
    await expect.poll(() => sends).toBe(1);
    await widget.getByRole("button", { name: "Close chat" }).click();
    await widget.getByRole("button", { name: "Open chat" }).click();
    await end.click();
    await expect(status).toHaveText("Ending chat…");
    await expect(end).toBeDisabled();
    await expect(input).toHaveValue("");
    await expect(bubbles).toHaveCount(0);
    releaseEnd();

    await expect(widget.getByRole("alert")).toHaveText("Could not confirm that the chat ended.");
    const retry = widget.getByRole("button", { name: "Retry" });
    await expect(input).toBeDisabled();
    releaseReply();
    await expect(widget).toHaveAttribute("data-send-settled", "true");
    await expect(widget).toHaveAttribute("data-load-settled", "true");
    await expect(bubbles).toHaveCount(0);
    await expect(widget.getByRole("alert")).toHaveText("Could not confirm that the chat ended.");
    await retry.click();
    await expect(status).toHaveText("Chat ended.");
    await expect(retry).toBeHidden();
    expect(endTokens).toHaveLength(2);
    expect(endTokens[0]).toMatch(/^Bearer /);
    expect(endTokens[1]).toBe(endTokens[0]);
    expect(calls).not.toContain("POST /api/v1/auth/session_token/refresh");

    await expect(bubbles).toHaveCount(0);
    await expect(input).toBeDisabled();
  } finally {
    releaseEnd();
    releaseReply();
  }
});

test("widget End chat clears an authenticated visit and the next visit loads the saved conversation", async ({ page }) => {
  const botId = "fixture-bot";
  const calls = await mockConversationRoutes(page, botId);
  const claims = { session_kind: "authenticated", user_id: "fixture-user" };
  const conversationId = "fixture-conversation";
  const tokens = {
    initialToken: testToken(botId, { ...claims, jti: "initial" }),
    resumedToken: testToken(botId, { ...claims, jti: "resumed", conversation_id: conversationId }),
  };
  const widget = page.locator("chatbot-widget");
  const attach = (saved?: string) => widget.evaluate((element: ChatWidget, options) => {
    const { botId, initialToken, resumedToken, conversationId, saved } = options;
    element.client = new window.widgetFixture.Chatbot({
      endpoint: location.origin, bot_id: botId, token: initialToken, conversation_id: saved,
      token_provider: async (context) => {
        if (context.conversation_id !== conversationId) {
          throw new Error("Expected a saved conversation hint");
        }
        return resumedToken;
      },
    });
  }, { botId, ...tokens, conversationId, saved });

  await attach(conversationId);
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(widget.getByRole("listitem")).toHaveCount(1);
  await widget.getByRole("button", { name: "End chat" }).click();
  await expect(widget.getByRole("status")).toHaveText("Chat ended.");
  await expect(widget.getByRole("listitem")).toHaveCount(0);
  expect(await page.evaluate(() => Object.values(localStorage))).toContain(conversationId);
  await attach();
  await expect(widget.getByRole("listitem")).toHaveCount(1);
  expect(calls).toEqual([
    "GET /api/v1/conversations/fixture-conversation/messages",
    "DELETE /api/v1/auth/session",
    "GET /api/v1/conversations/fixture-conversation/messages",
  ]);
});

test("theme defaults and client options style the widget without affecting another instance", async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 800 });
  await mockConversationRoutes(page, "fixture-bot", [fixtureMessage, {
    ...fixtureMessage, id: "user", role: "user", content: "Question",
  }]);
  const widget = page.locator("chatbot-widget");
  const panel = widget.getByRole("region", { name: "Chat" });
  const send = widget.getByRole("button", { name: "Send" });
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(panel).toHaveCSS("width", "360px");
  await expect(panel).toHaveCSS("height", "560px");
  await expect(panel).toHaveCSS("border-top-left-radius", "16px");
  await expect(panel).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(panel).toHaveCSS("color", "rgb(17, 24, 39)");
  await expect(send).toHaveCSS("border-top-color", "rgb(37, 99, 235)");

  await attachComposerClient(page, undefined, {
    primary_color: "#087f5b", background_color: "#f1f7f6", text_color: "#15332b",
    border_radius: "8px", width: "420px", height: "480px",
  });
  await expect(panel).toHaveCSS("width", "420px");
  await expect(panel).toHaveCSS("height", "480px");
  await expect(panel).toHaveCSS("border-top-left-radius", "8px");
  await expect(panel).toHaveCSS("background-color", "rgb(241, 247, 246)");
  await expect(widget.getByRole("textbox", { name: "Message" })).toHaveCSS("background-color", "rgb(241, 247, 246)");
  await expect(send).toHaveCSS("border-top-color", "rgb(8, 127, 91)");
  await expect(widget.getByRole("button", { name: "Close chat" })).toHaveCSS("border-top-color", "rgb(8, 127, 91)");
  const bubbles = widget.getByRole("listitem");
  await expect(bubbles.first()).toHaveCSS("color", "rgb(21, 51, 43)");
  expect(await bubbles.nth(1).evaluate(element => getComputedStyle(element).backgroundColor))
    .not.toBe(await bubbles.first().evaluate(element => getComputedStyle(element).backgroundColor));

  await page.evaluate(() => document.querySelector("main")!.append(document.createElement("chatbot-widget")));
  const other = page.locator("chatbot-widget").nth(1);
  await other.getByRole("button", { name: "Open chat" }).click();
  await expect(other.getByRole("region", { name: "Chat" })).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(other.getByRole("button", { name: "Send" })).toHaveCSS("border-top-color", "rgb(37, 99, 235)");
  await expect(page.locator("chatbot-widget").first().getByRole("region", { name: "Chat" }))
    .toHaveCSS("background-color", "rgb(241, 247, 246)");
});

test("theme follows client changes and reconnects while retaining host CSS overrides", async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 800 });
  await mockConversationRoutes(page, "fixture-bot");
  const widget = page.locator("chatbot-widget");
  const panel = widget.getByRole("region", { name: "Chat" });
  const send = widget.getByRole("button", { name: "Send" });
  await widget.evaluate(element => element.style.setProperty("--chatbot-text-color", "#000080"));
  await attachComposerClient(page, undefined, { primary_color: "purple", width: "440px", height: "480px" });
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(send).toHaveCSS("border-top-color", "rgb(128, 0, 128)");
  await widget.evaluate(element => {
    const parent = element.parentElement!;
    element.remove();
    parent.append(element);
  });
  await expect(panel).toHaveCSS("width", "440px");
  await expect(send).toHaveCSS("border-top-color", "rgb(128, 0, 128)");

  await attachComposerClient(page, undefined, { primary_color: "invalid-color", height: "-10px", width: "380px" });
  await expect(panel).toHaveCSS("width", "380px");
  await expect(panel).toHaveCSS("height", "560px");
  await expect(panel).toHaveCSS("color", "rgb(0, 0, 128)");
  await expect(send).toHaveCSS("border-top-color", "rgb(37, 99, 235)");

  await widget.evaluate((element: ChatWidget) => { element.client = undefined; });
  await expect(panel).toHaveCSS("width", "360px");
  await expect(panel).toHaveCSS("color", "rgb(0, 0, 128)");
});

test("theme corner placement keeps an oversized panel inside a small viewport", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 420 });
  await mockConversationRoutes(page, "fixture-bot");
  const widget = page.locator("chatbot-widget");
  const panel = widget.getByRole("region", { name: "Chat" });
  await attachComposerClient(page, undefined, { width: "720px", height: "800px", position: "bottom_right" });
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(widget).toHaveCSS("position", "fixed");
  await expect(panel).toHaveCSS("width", "288px");
  await expect(panel).toHaveCSS("height", "340px");
  const margins = () => widget.evaluate(element => {
    const box = element.getBoundingClientRect();
    const launcher = element.shadowRoot!.querySelector(".chat-launcher")!.getBoundingClientRect();
    return {
      left: box.left, right: window.innerWidth - box.right, top: box.top,
      bottom: window.innerHeight - box.bottom,
      launcherLeft: launcher.left - box.left, launcherRight: box.right - launcher.right,
    };
  });
  expect(await margins()).toMatchObject({ right: 16, bottom: 16, launcherRight: 0 });
  expect((await margins()).top).toBeGreaterThanOrEqual(0);
  await expect(widget.getByRole("textbox", { name: "Message" })).toBeInViewport();

  await attachComposerClient(page, undefined, { width: "720px", height: "800px", position: "bottom_left" });
  expect(await margins()).toMatchObject({ left: 16, bottom: 16, launcherLeft: 0 });
  await attachComposerClient(page);
  await expect(widget).toHaveCSS("position", "static");
});

test("accessibility keyboard flow keeps focus during sends and lets Tab leave the widget", async ({ page }) => {
  let releaseSend!: () => void;
  const pending = new Promise<void>(resolve => { releaseSend = resolve; });
  await mockConversationRoutes(page, "fixture-bot", [fixtureMessage], () => pending);
  await attachComposerClient(page);
  await page.evaluate(() => {
    const outside = document.createElement("button");
    outside.textContent = "Continue on host page";
    document.querySelector("main")!.append(outside);
  });
  const widget = page.locator("chatbot-widget");
  const launch = widget.locator(".chat-launcher");
  const panel = widget.getByRole("region", { name: "Chat" });
  const end = widget.getByRole("button", { name: "End chat", exact: true });
  const transcript = widget.getByRole("list", { name: "Chat messages" });
  const input = widget.getByRole("textbox", { name: "Message" });
  const send = widget.getByRole("button", { name: "Send message", exact: true });
  const outside = page.getByRole("button", { name: "Continue on host page" });
  const keyboard = page.keyboard;

  try {
    await keyboard.press("Tab");
    await expect(launch).toBeFocused();
    await expect(launch).toHaveAccessibleName("Open chat");
    await expect(launch).toHaveCSS("outline-style", "solid");
    await expect(launch).toHaveCSS("outline-width", "2px");
    await keyboard.press("Space");
    await expect(launch).toHaveAccessibleName("Close chat");
    await expect(launch).toHaveAttribute("aria-expanded", "true");
    await expect(transcript.getByRole("listitem")).toHaveCount(1);

    for (const control of [end, transcript, input]) {
      await keyboard.press("Tab");
      await expect(control).toBeFocused();
      await expect(control).toHaveCSS("outline-style", "solid");
    }
    await keyboard.type("Keyboard message");
    await keyboard.press("Tab");
    await expect(send).toBeFocused();
    await expect(send).toHaveCSS("outline-style", "solid");
    await keyboard.press("Space");
    await expect(widget.getByRole("status")).toHaveText("Sending message…");
    await expect(input).toBeFocused();
    await expect(input).toHaveAttribute("readonly", "");
    await expect(send).toBeDisabled();

    await keyboard.press("Tab");
    await expect(outside).toBeFocused();
    await keyboard.press("Escape");
    await expect(panel).toBeVisible();
  } finally {
    releaseSend();
  }
  await expect(transcript.getByRole("listitem")).toHaveCount(3);
  await expect(input).toBeEditable();
  await expect(outside).toBeFocused();
  await keyboard.press("Shift+Tab");
  await expect(input).toBeFocused();
  await keyboard.press("Escape");
  await expect(launch).toBeFocused();
  await expect(launch).toHaveAttribute("aria-expanded", "false");
  await keyboard.press("Tab");
  await expect(outside).toBeFocused();

  await keyboard.press("Shift+Tab");
  await keyboard.press("Enter");
  await expect(launch).toHaveAttribute("aria-expanded", "true");
  await keyboard.press("Tab");
  await expect(end).toBeFocused();
  await keyboard.press("Space");
  await expect(widget.getByRole("status")).toHaveText("Chat ended.");
  await expect(launch).toBeFocused();
});

test("accessibility tree exposes persistent progress and error announcements with a named Retry", async ({ page }) => {
  let releaseSend!: () => void;
  const pending = new Promise<void>(resolve => { releaseSend = resolve; });
  const calls = await mockConversationRoutes(page, "fixture-bot", [fixtureMessage], async () => {
    await pending;
    return 502;
  });
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  const status = widget.getByRole("status");
  const alert = widget.getByRole("alert");
  const panel = widget.getByRole("region", { name: "Chat" });
  await expect(status).toBeAttached();
  await expect(alert).toBeAttached();
  const connection = await page.context().newCDPSession(page);
  const livePolicy = async (role: string) => {
    const { nodes } = await connection.send("Accessibility.getFullAXTree");
    const node = nodes.find(item => !item.ignored && item.role?.value === role);
    const props = node?.properties ?? [];
    return [
      props.find(prop => prop.name === "live")?.value.value,
      props.find(prop => prop.name === "atomic")?.value.value,
    ];
  };
  try {
    await expect.poll(() => livePolicy("status")).toEqual(["polite", true]);
    await expect.poll(() => livePolicy("alert")).toEqual(["assertive", true]);
    await widget.getByRole("button", { name: "Open chat" }).click();
    const input = widget.getByRole("textbox", { name: "Message" });
    await input.fill("Keep this draft");
    await input.press("Enter");
    await expect(status).toHaveText("Sending message…");
    await expect(widget.locator(".chat-progress")).toHaveText("Sending message…");
    await expect(input).toBeFocused();
    releaseSend();

    await expect(alert).toHaveText("Temporary failure");
    await expect(input).toBeFocused();
    await expect(input).toHaveValue("Keep this draft");
    await page.keyboard.press("Shift+Tab");
    const retry = widget.getByRole("button", { name: "Retry sending message", exact: true });
    await expect(retry).toBeFocused();
    await expect(retry).toHaveAccessibleDescription("Temporary failure");
    await expect(retry).toHaveCSS("outline-style", "solid");
    await page.keyboard.press("Enter");
    await expect.poll(() => calls.filter(call => call.endsWith("/messages") && call.startsWith("POST")).length).toBe(2);
    await expect(alert).toHaveText("Temporary failure");
    await expect(input).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(panel).toBeHidden();
    await expect(status).toBeEmpty();
    await expect(alert).toBeEmpty();
  } finally {
    releaseSend();
    await connection.detach();
  }
});

test("accessibility contrast and focus indicators hold for default and dark themes", async ({ page }) => {
  await mockConversationRoutes(page, "fixture-bot", [fixtureMessage, {
    ...fixtureMessage, id: "user", role: "user", content: "User message",
  }]);
  await attachComposerClient(page);
  const widget = page.locator("chatbot-widget");
  await widget.getByRole("button", { name: "Open chat" }).click();
  const input = widget.getByRole("textbox", { name: "Message" });
  const contrasts = () => widget.evaluate(element => {
    const root = element.shadowRoot!;
    const panel = getComputedStyle(root.querySelector(".chat-panel")!);
    const textarea = root.querySelector(".chat-input")!;
    const inputStyle = getComputedStyle(textarea);
    const button = getComputedStyle(root.querySelector(".chat-send")!);
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 1;
    const context = canvas.getContext("2d", { willReadFrequently: true })!;
    const luminance = (color: string) => {
      context.clearRect(0, 0, 1, 1);
      context.fillStyle = color;
      context.fillRect(0, 0, 1, 1);
      const [r, g, b] = Array.from(context.getImageData(0, 0, 1, 1).data.slice(0, 3), value => {
        const channel = value / 255;
        return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
    };
    const ratio = (color: string, background: string) => {
      const foreground = luminance(color);
      const surface = luminance(background);
      return (Math.max(foreground, surface) + 0.05) / (Math.min(foreground, surface) + 0.05);
    };
    return {
      text: [
        ratio(panel.color, panel.backgroundColor),
        ratio(button.color, button.backgroundColor),
        ratio(getComputedStyle(textarea, "::placeholder").color, inputStyle.backgroundColor),
        ...Array.from(root.querySelectorAll(".chat-message"), message => {
          const bubble = getComputedStyle(message);
          return ratio(bubble.color, bubble.backgroundColor);
        }),
      ],
      indicators: [ratio(inputStyle.outlineColor, panel.backgroundColor), ratio(button.borderTopColor, panel.backgroundColor)],
    };
  });

  for (const theme of [undefined, { background_color: "#111827", text_color: "#f9fafb", primary_color: "#8ab4f8" }]) {
    if (theme) {
      await attachComposerClient(page, undefined, theme);
    }
    await expect(widget.getByRole("listitem")).toHaveCount(2);
    await expect(input).toBeEditable();
    await input.fill("Test contrast");
    await input.focus();
    await expect(input).toHaveCSS("outline-width", "2px");
    const { text, indicators } = await contrasts();
    expect(Math.min(...text)).toBeGreaterThanOrEqual(4.5);
    expect(Math.min(...indicators)).toBeGreaterThanOrEqual(3);
  }
  await page.emulateMedia({ forcedColors: "active" });
  await expect(input).toHaveCSS("outline-style", "solid");
  await expect(input).toHaveCSS("outline-width", "2px");
});

test("mounted widget reuses its panel and emits visibility changes from the client and launcher", async ({ page }) => {
  const calls = await mockConversationRoutes(page, "fixture-bot");
  await page.evaluate(token => {
    const main = document.querySelector("main")!;
    main.insertAdjacentHTML("beforeend", '<div id="mount-one"></div><div id="mount-two"></div>');
    const bot = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: "fixture-bot", token });
    const events: string[] = [];
    for (const event of ["open", "close"] as const) {
      bot.on(event, () => { events.push(event); main.dataset.visibility = events.join(","); });
    }
    bot.mount("#mount-one");
    bot.mount("#mount-one");
  }, testToken("fixture-bot"));
  const widget = page.locator("#mount-one > chatbot-widget");
  await expect(widget).toHaveCount(1);
  await expect(widget.getByRole("button", { name: "Open chat" })).toBeVisible();
  expect(calls).toEqual([]);

  await widget.evaluate((element: ChatWidget) => {
    element.client!.open();
    element.client!.open();
  });
  await expect(widget.getByRole("listitem")).toHaveText("AssistantHello");
  await widget.evaluate((element: ChatWidget) => {
    element.client!.close();
    element.client!.close();
    element.client!.toggle();
  });
  await widget.getByRole("button", { name: "Close chat" }).click();
  await widget.getByRole("button", { name: "Open chat" }).click();
  await expect(page.locator("main")).toHaveAttribute("data-visibility", "open,close,open,close,open");

  await widget.getByRole("textbox").fill("Move this draft");
  const reused = await widget.evaluate((element: ChatWidget) => {
    const target = document.querySelector<HTMLElement>("#mount-two")!;
    element.client!.mount(target);
    return target.firstElementChild === element;
  });
  expect(reused).toBe(true);
  await expect(widget).toHaveCount(0);
  const moved = page.locator("#mount-two > chatbot-widget");
  await expect(moved.getByRole("button", { name: "Close chat" })).toBeVisible();
  await expect(moved.getByRole("textbox")).toHaveValue("Move this draft");
  await expect(moved.getByRole("listitem")).toHaveText("AssistantHello");
  await expect(page.locator("main")).toHaveAttribute("data-visibility", "open,close,open,close,open");
  expect(calls).toEqual([
    "POST /api/v1/conversations", "GET /api/v1/conversations/fixture-conversation/messages",
  ]);
});

test("mounted widget honors initial options and destroy ignores a pending send", async ({ page }) => {
  let releaseSend!: () => void;
  const pending = new Promise<void>(resolve => { releaseSend = resolve; });
  const calls = await mockConversationRoutes(page, "fixture-bot", [], () => pending);
  await page.evaluate(token => {
    const target = document.createElement("div");
    target.id = "mounted";
    document.querySelector("main")!.append(target);
    const bot = new window.widgetFixture.Chatbot({
      endpoint: location.origin, bot_id: "fixture-bot", token, initially_open: true,
      welcome_message: "<strong>Welcome</strong>",
    });
    bot.on("open", () => { target.dataset.opened = String(Number(target.dataset.opened ?? 0) + 1); });
    bot.on("close", () => { target.dataset.closed = "true"; });
    bot.on("message", () => { target.dataset.received = "true"; });
    bot.mount(target);
  }, testToken("fixture-bot"));
  const target = page.locator("#mounted");
  const widget = target.locator("chatbot-widget");
  await expect(target).toHaveAttribute("data-opened", "1");
  await expect(widget.getByRole("button", { name: "Close chat" })).toBeVisible();
  await expect(widget.getByText("<strong>Welcome</strong>")).toBeVisible();
  await expect(widget.locator("strong")).toHaveCount(0);

  try {
    await widget.evaluate((element: ChatWidget) => {
      const destination = element.parentElement!;
      void element.client!.send_message("In flight").then(
        () => { destination.dataset.result = "completed"; },
        (error: { code: string }) => { destination.dataset.result = error.code; },
      );
    });
    await expect.poll(() => calls.at(-1)).toBe("POST /api/v1/conversations/fixture-conversation/messages");
    const detached = await widget.evaluate((element: ChatWidget) => {
      const bot = element.client!;
      bot.destroy();
      bot.destroy();
      return !element.isConnected && element.client === undefined && bot.messages.length === 0;
    });
    expect(detached).toBe(true);
  } finally {
    releaseSend();
  }
  await expect(widget).toHaveCount(0);
  await expect(target).toHaveAttribute("data-result", "INVALID_REQUEST");
  await expect(target).not.toHaveAttribute("data-received", "true");
  await expect(target).not.toHaveAttribute("data-closed", "true");
  expect(calls).not.toContain("DELETE /api/v1/auth/session");
});

test("mount validates targets and registers the widget in an iframe without replacing existing definitions", async ({ page }) => {
  await mockConversationRoutes(page, "fixture-bot");
  const results = await page.evaluate(async token => {
    const iframe = document.createElement("iframe");
    iframe.id = "widget-frame";
    const occupied = document.createElement("iframe");
    await Promise.all([iframe, occupied].map(frame => new Promise<void>(resolve => {
      frame.addEventListener("load", () => resolve(), { once: true });
      frame.srcdoc = '<!doctype html><div id="frame-mount"></div>';
      document.body.append(frame);
    })));
    const occupiedView = occupied.contentDocument!.defaultView!;
    const otherElement = class extends occupiedView.HTMLElement {};
    occupiedView.customElements.define("chatbot-widget", otherElement);

    const bot = new window.widgetFixture.Chatbot({ endpoint: location.origin, bot_id: "fixture-bot", token });
    const errors = ["#missing", "[", occupied.contentDocument!.body].map(target => {
      try {
        bot.mount(target);
      } catch (error) {
        return (error as { code?: string }).code;
      }
      return "accepted";
    });
    bot.mount(iframe.contentDocument!.querySelector<HTMLElement>("#frame-mount")!);
    bot.open();
    const initialElement = iframe.contentDocument!.querySelector<ChatWidget>("chatbot-widget")!;
    const mainMount = document.createElement("div");
    mainMount.id = "main-re-mount";
    document.querySelector("main")!.append(mainMount);
    bot.mount(mainMount);
    const movedElement = mainMount.querySelector<ChatWidget>("chatbot-widget")!;
    const movedAcrossDocs = movedElement !== initialElement
      && movedElement.ownerDocument === document
      && iframe.contentDocument!.querySelector("chatbot-widget") === null
      && movedElement.isOpen;
    // Keydown on an adopted frameless document without defaultView must not throw.
    const frameless = document.implementation.createHTMLDocument("frameless");
    const detachedCopy = document.createElement("chatbot-widget") as ChatWidget;
    detachedCopy.client = bot;
    frameless.body.append(detachedCopy);
    detachedCopy.shadowRoot!.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    detachedCopy.client = undefined;
    bot.mount(iframe.contentDocument!.querySelector<HTMLElement>("#frame-mount")!);
    return {
      errors,
      movedAcrossDocs,
      collisionPreserved: occupiedView.customElements.get("chatbot-widget") === otherElement,
    };
  }, testToken("fixture-bot"));
  expect(results).toEqual({
    errors: ["INVALID_REQUEST", "INVALID_REQUEST", "INVALID_REQUEST"],
    movedAcrossDocs: true,
    collisionPreserved: true,
  });

  const widget = page.frameLocator("#widget-frame").locator("chatbot-widget");
  await expect(widget.getByRole("listitem")).toHaveText("AssistantHello");
  await widget.getByRole("button", { name: "End chat" }).focus();
  await page.keyboard.press("Escape");
  await expect(widget.getByRole("button", { name: "Open chat" })).toBeFocused();
});
