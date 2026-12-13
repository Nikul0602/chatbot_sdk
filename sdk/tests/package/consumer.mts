import { ApiClient, Chatbot, type ChatbotOptions, type Message } from "@chatbot-platform/sdk";

// @ts-expect-error The internal conversation store is private to the package.
import type { ConversationStore } from "@chatbot-platform/sdk";
// @ts-expect-error The internal event emitter is private to the package.
import type { EventEmitter } from "@chatbot-platform/sdk";
// @ts-expect-error Widget registration is exposed through Chatbot.mount().
import type { registerChatWidget } from "@chatbot-platform/sdk";
// @ts-expect-error The client bridge is private to the package.
import type { registerClientBridge } from "@chatbot-platform/sdk";

declare const options: ChatbotOptions;
const bot = new Chatbot(options);
const transport = new ApiClient(options);
const unsubscribe = bot.on("message", (message: Message) => { void message.content; });
bot.mount("#chatbot");
unsubscribe();
void transport.createConversation();
