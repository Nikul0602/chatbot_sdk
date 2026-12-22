import { expect, test } from "@playwright/test";
import { build } from "tsup";
import type { ChatWidget } from "../../src/ui/chat_widget";

const host = "http://localhost:3000";
const botId = "00000000-0000-0000-0000-000000000002";
const installationKey = "live-test-installation-key-0000000000000000";
const actor = "phase-5-visitor";

test("Phase 5 widget sends, recovers, ends, and resumes over the live local stack", async ({ page, request }, info) => {
  test.setTimeout(60_000);
  const { endpoint } = info.project.metadata as { endpoint: string };
  const outDir = info.outputPath("bundle");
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

  async function issueToken(external_user_id?: string, conversation_id?: string): Promise<string> {
    const response = await request.post(`${endpoint}/api/v1/auth/session_token`, {
      headers: { Authorization: `Bearer ${installationKey}` },
      data: { bot_id: botId, external_user_id, conversation_id },
    });
    expect(response.status(), "trusted host issues a live session token").toBe(200);
    return (await response.json() as { session_token: string }).session_token;
  }

  // Node supplies the trusted host's token endpoint so the key stays server-side.
  const requestedScopes: (string | undefined)[] = [];
  await page.route(`${host}/token`, async route => {
    const { conversation_id } = route.request().postDataJSON() as { conversation_id?: string };
    requestedScopes.push(conversation_id);
    await route.fulfill({ json: { token: await issueToken(actor, conversation_id) } });
  });
  await page.goto(host);
  await page.addScriptTag({ path: `${outDir}/widget.js` });

  const mount = (token: string, authenticated: boolean) => page.evaluate(({ endpoint, botId, token, authenticated }) => {
    const container = document.querySelector<HTMLElement>("#chat")!;
    const bot = new window.widgetFixture.Chatbot({
      endpoint, bot_id: botId, token, initially_open: authenticated,
      welcome_message: "Welcome to the live chat",
      token_provider: authenticated ? async (context) => {
        const response = await fetch("/token", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(context),
        });
        if (!response.ok) throw new Error("Host token request failed");
        return (await response.json() as { token: string }).token;
      } : undefined,
    });
    bot.on("error", error => { container.dataset.error = error.code; });
    bot.mount(authenticated ? container : "#chat");
  }, { endpoint, botId, token, authenticated });

  const anonymousToken = await issueToken();
  await mount(anonymousToken, false);
  const widget = page.locator("#chat > chatbot-widget");
  const panel = widget.getByRole("region", { name: "Chat" });
  const input = widget.getByRole("textbox", { name: "Message" });
  const history = widget.getByRole("listitem");
  const send = async (content: string) => {
    await input.fill(content);
    await input.press("Enter");
  };

  await expect(panel).toBeHidden();
  await widget.evaluate((element: ChatWidget) => element.client!.open());
  await expect(widget.getByText("Welcome to the live chat")).toBeVisible();
  await send("Live anonymous message");
  await expect(history).toHaveCount(2);
  await expect(history.nth(0)).toContainText("Live anonymous message");
  await expect(history.nth(1)).toContainText('"history_count": 1');
  const anonymousConversation = await widget.evaluate((element: ChatWidget) => element.client!.conversation_id!);

  await send("llm-failure");
  await expect(page.locator("#chat")).toHaveAttribute("data-error", "AI_PROVIDER_ERROR");
  await expect(widget.getByRole("alert")).not.toBeEmpty();
  await expect(input).toHaveValue("llm-failure");
  const retry = page.waitForResponse(response => response.request().method() === "POST"
    && response.url() === `${endpoint}/api/v1/conversations/${anonymousConversation}/messages`);
  await widget.getByRole("button", { name: "Retry sending message" }).click();
  expect((await retry).status()).toBe(502);
  await expect(history).toHaveCount(2);
  await expect(input).toBeEditable();
  await send("Live follow-up");
  await expect(history).toHaveCount(4);
  await expect(history.nth(3)).toContainText('"history_count": 3');

  await widget.evaluate((element: ChatWidget) => element.client!.close());
  await expect(panel).toBeHidden();
  await widget.evaluate((element: ChatWidget) => element.client!.toggle());
  await expect(history).toHaveCount(4);
  let failEndOnce = true;
  await page.route(`${endpoint}/api/v1/auth/session`, async route => {
    if (failEndOnce && route.request().method() === "DELETE") {
      failEndOnce = false;
      return route.fulfill({ status: 503 });
    }
    return route.continue();
  });
  await widget.getByRole("button", { name: "End chat" }).click();
  await expect(widget.getByRole("alert")).toHaveText("Could not confirm that the chat ended.");
  await widget.getByRole("button", { name: "Retry ending chat" }).click();
  await expect(widget.getByRole("status")).toHaveText("Chat ended.");
  await expect(history).toHaveCount(0);
  await page.unroute(`${endpoint}/api/v1/auth/session`);
  const oldAccess = await request.get(`${endpoint}/api/v1/conversations/${anonymousConversation}/messages`, {
    headers: { Authorization: `Bearer ${anonymousToken}` },
  });
  expect(oldAccess.status()).toBe(401);
  await widget.evaluate((element: ChatWidget) => element.client!.destroy());
  await expect(widget).toHaveCount(0);

  const secondAnonymousToken = await issueToken();
  await mount(secondAnonymousToken, false);
  await widget.evaluate((element: ChatWidget) => element.client!.open());
  await expect(widget.getByText("Welcome to the live chat")).toBeVisible();
  await expect(history).toHaveCount(0);
  await send("Second anonymous visit");
  await expect(history).toHaveCount(2);
  const secondConversation = await widget.evaluate((element: ChatWidget) => element.client!.conversation_id!);
  expect(secondConversation).not.toBe(anonymousConversation);
  const priorConversation = await request.get(`${endpoint}/api/v1/conversations/${anonymousConversation}/messages`, {
    headers: { Authorization: `Bearer ${secondAnonymousToken}` },
  });
  expect(priorConversation.status()).toBe(404);
  await widget.getByRole("button", { name: "End chat" }).click();
  await expect(widget.getByRole("status")).toHaveText("Chat ended.");
  await expect(history).toHaveCount(0);
  await widget.evaluate((element: ChatWidget) => element.client!.destroy());
  await expect(widget).toHaveCount(0);

  await mount(await issueToken(actor), true);
  await expect(widget.getByRole("button", { name: "Close chat" })).toBeVisible();
  await send("Live authenticated message");
  await expect(history).toHaveCount(2);
  const savedConversation = await widget.evaluate((element: ChatWidget) => element.client!.conversation_id!);
  await widget.getByRole("button", { name: "End chat" }).click();
  await expect(widget.getByRole("status")).toHaveText("Chat ended.");
  await widget.evaluate((element: ChatWidget) => element.client!.destroy());

  await mount(await issueToken(actor), true);
  await expect(history).toHaveCount(2);
  await expect(history.first()).toContainText("Live authenticated message");
  expect(await widget.evaluate((element: ChatWidget) => element.client!.conversation_id)).toBe(savedConversation);
  expect(requestedScopes).toEqual([undefined, savedConversation]);
  await widget.getByRole("button", { name: "End chat" }).click();
  await expect(widget.getByRole("status")).toHaveText("Chat ended.");
  await widget.evaluate((element: ChatWidget) => element.client!.destroy());
  await expect(widget).toHaveCount(0);
});
