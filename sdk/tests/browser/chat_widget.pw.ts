import { expect, test as base, type Page } from "@playwright/test";
import { build } from "tsup";

import type { Message } from "../../src/types";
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

function testToken(botId: string): string {
  const claims = btoa(JSON.stringify({
    bot_id: botId,
    session_kind: "anonymous",
    exp: Math.floor(Date.now() / 1000) + 900,
  }));
  return `header.${claims.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "")}.signature`;
}

const fixtureMessage = {
  id: "fixture-message", role: "assistant", content: "Hello", created_at: "2026-12-10T00:00:00Z",
} satisfies Message;

async function mockConversationRoutes(
  page: Page,
  botId: string,
  history: Message[] = [fixtureMessage],
): Promise<string[]> {
  const calls: string[] = [];
  let sendCount = 0;
  await page.route(`${origin}/api/v1/**`, route => {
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
      const { content } = request.postDataJSON() as { content: string };
      sendCount++;
      return route.fulfill({ json: {
        user_message: { ...fixtureMessage, id: `user-${sendCount}`, role: "user", content },
        assistant_message: { ...fixtureMessage, id: `assistant-${sendCount}`, content: "New reply" },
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
    const { ChatWidget, registerChatWidget } = window.widgetFixture;
    registerChatWidget();
    return element instanceof ChatWidget && Boolean(element.shadowRoot?.querySelector("button"));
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
  expect(detachedBubbleCount).toBe(0);
  await expect(bubbles).toHaveCount(4);
  await expect(widget.locator('[aria-live="polite"]')).toBeEmpty();

  await widget.evaluate((element: ChatWidget) => element.client!.end_session());
  await expect(bubbles).toHaveCount(0);
  await expect(list).not.toHaveAttribute("tabindex", /.*/);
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
