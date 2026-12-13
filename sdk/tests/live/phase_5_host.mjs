import { createServer } from "node:http";

if (process.env.CHATBOT_LIVE_TESTS !== "1") {
  throw new Error("Set CHATBOT_LIVE_TESTS=1 for the disposable live acceptance stack.");
}

// A real loopback navigation gives Chrome the host page's correct address space.
createServer((request, response) => {
  if (request.method === "GET" && request.url === "/") {
    response.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    response.end('<!doctype html><title>Local widget acceptance</title><main id="chat"></main>');
    return;
  }
  response.writeHead(404);
  response.end();
}).listen(3000, "127.0.0.1");
