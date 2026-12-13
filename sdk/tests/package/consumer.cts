import sdk = require("@chatbot-platform/sdk");

declare const options: sdk.ChatbotOptions;
const bot = new sdk.Chatbot(options);
const transport = new sdk.ApiClient(options);
bot.mount(document.createElement("div"));
void transport.createConversation();
