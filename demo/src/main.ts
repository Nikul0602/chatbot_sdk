import { Chatbot } from "@chatbot-platform/sdk";

interface DemoSession {
  endpoint: string;
  bot_id: string;
  session_token: string;
}

const connection = document.querySelector<HTMLElement>("#connection")!;
const status = connection.querySelector("p")!;
const retry = connection.querySelector("button")!;

async function startChat(): Promise<void> {
  retry.hidden = true;
  status.textContent = "Starting a local session…";
  let bot: Chatbot | undefined;
  try {
    const response = await fetch("/demo/session", {
      method: "POST",
      cache: "no-store",
      signal: AbortSignal.timeout(12_000),
    });
    if (!response.ok) {
      status.textContent = response.status === 503
        ? "Configure the installation key in the repository .env file and restart the demo."
        : "Couldn’t start a session. Check the local API and demo settings.";
      retry.hidden = false;
      return;
    }
    const { endpoint, bot_id, session_token: token }: DemoSession = await response.json();
    bot = new Chatbot({
      endpoint, bot_id, token,
      initially_open: true,
      welcome_message: "Hi! What would you like to ask?",
      theme: {
        primary_color: "#5045d8",
        text_color: "#242441",
        width: "410px",
        height: "clamp(340px, 58dvh, 540px)",
        border_radius: "14px",
      },
    });
    bot.mount("#chatbot");
    connection.hidden = true;
  } catch {
    bot?.destroy();
    status.textContent = "Couldn’t load the widget. Check your local connection and try again.";
    retry.hidden = false;
  }
}

retry.addEventListener("click", startChat);
void startChat();
