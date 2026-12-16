import { expect, test } from "@playwright/test";

const host = "http://localhost:5173";
const installationKey = "live-test-installation-key-0000000000000000";

test("Phase 6 demo exchanges a token, chats and ends the anonymous session", async ({ page, request }) => {
  const requests: string[] = [];
  page.on("request", req => {
    requests.push(JSON.stringify([req.url(), req.headers(), req.postData()]));
  });

  // Exercise recovery before using the real host and disposable backend.
  await page.route(`${host}/demo/session`, route => route.fulfill({ status: 502 }), { times: 1 });
  await page.goto(host);
  await expect(page.locator("chatbot-widget")).toHaveCount(0);
  const session = page.waitForResponse(`${host}/demo/session`);
  await page.getByRole("button", { name: "Try again" }).click();
  const response = await session;
  expect(response.status()).toBe(200);
  expect(response.headers()["cache-control"]).toBe("no-store");
  const data = await response.json();
  expect(Object.keys(data).sort()).toEqual(["bot_id", "endpoint", "session_token"]);
  expect(JSON.stringify(data).includes(installationKey)).toBe(false);

  const widget = page.locator("#chatbot > chatbot-widget");
  const input = widget.getByRole("textbox", { name: "Message" });
  await expect(input).toBeEditable();
  const sent = page.waitForResponse(res => res.request().method() === "POST"
    && res.url().endsWith("/messages"));
  await input.fill("Hello from the SDK demo");
  await input.press("Enter");
  const historyUrl = (await sent).url();
  const messages = widget.getByRole("listitem");
  await expect(messages).toHaveCount(2);
  await expect(messages.last()).toContainText('"history_count": 1');
  await page.setViewportSize({ width: 375, height: 760 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await widget.getByRole("button", { name: "End chat" }).click();
  await expect(widget.getByRole("status")).toHaveText("Chat ended.");
  await expect(messages).toHaveCount(0);
  const revoked = await request.get(historyUrl, {
    headers: { Authorization: `Bearer ${data.session_token}` },
  });
  expect(revoked.status()).toBe(401);
  expect(requests.some(item => item.includes(installationKey) || item.includes("/auth/session_token"))).toBe(false);
});
