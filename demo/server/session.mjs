const defaultBot = "00000000-0000-0000-0000-000000000002";

function localEndpoint(value) {
  const url = new URL(value);
  if (!["http:", "https:"].includes(url.protocol)
      || !["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
      || url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
    throw new Error("DEMO_API_ENDPOINT must be a loopback HTTP or HTTPS origin.");
  }
  return url.origin;
}

export function sessionMiddleware({
  key, origin, botId = defaultBot, endpoint = "http://127.0.0.1:8000",
}, request = fetch) {
  const api = localEndpoint(endpoint);
  const host = new URL(origin).host;

  return async (req, res, next) => {
    if (req.url !== "/demo/session") return next();

    function reply(status, data) {
      res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
      res.end(JSON.stringify(data));
    }

    if (req.method !== "POST") {
      res.setHeader("Allow", "POST");
      return reply(405, { error: "Use POST." });
    }
    if (req.headers.host !== host || req.headers.origin !== origin) {
      return reply(403, { error: "Local demo requests only." });
    }
    if (!key || key.length < 32) {
      return reply(503, { error: "Demo host is not configured." });
    }

    // The host chooses the bot. No client-supplied identity or endpoint is forwarded.
    try {
      const response = await request(`${api}/api/v1/auth/session_token`, {
        method: "POST",
        headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
        body: JSON.stringify({ bot_id: botId }),
        redirect: "error",
        signal: AbortSignal.timeout(10_000),
      });
      if (response.ok) {
        const result = await response.json();
        if (result.bot_id === botId && typeof result.session_token === "string"
            && result.session_token.trim() && result.session_token !== key) {
          return reply(200, { endpoint: api, bot_id: botId, session_token: result.session_token });
        }
      }
    } catch {
      // Never relay backend error bodies, request headers or stack traces.
    }
    return reply(502, { error: "Could not start a local session." });
  };
}
