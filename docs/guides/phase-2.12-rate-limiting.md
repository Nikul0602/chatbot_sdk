# Phase 2.12: Redis-backed rate limiting

Phase 2.12 adds two backend request guardrails to the chatbot platform:

1. A per-session sliding-window limit.
2. An installation-wide daily request limit.

Both limits are enforced by Redis for the same conversation requests. They
are platform guardrails and do not represent provider-issued quotas, tokens,
prices, or account balances.

## Implemented behavior

### Per-session sliding window

Each verified SDK session is allowed up to a configurable number of accepted
requests during a configurable rolling time window.

Defaults:

- 25 accepted requests.
- 60-second window.

The session key includes the bot ID and session ID:

```text
chatbot:rate-limit:session:{bot_id}:{session_id}
```

Redis stores request timestamps in a sorted set for this key. When a request
arrives, the Lua script removes entries older than the configured window and
counts the remaining entries.

When the count is already at the limit, the session is rejected. The
`Retry-After` value is calculated from the oldest still-active request, so it
indicates when the oldest entry leaves the window.

### Installation-wide UTC-day limit

All verified sessions for one backend installation share an installation-wide
daily counter.

Defaults:

- 15,000 accepted session requests.
- One UTC calendar day.

The Redis key identifies the UTC day:

```text
chatbot:rate-limit:installation:{YYYYMMDD}
```

The key expires after the remaining seconds in that UTC day. A session created
after the installation limit is reached cannot reset or bypass the installation
allowance.

The daily counter is incremented only after both the installation check and
session-window check accept the request.

## Configuration

The settings are loaded from the repository-root `.env` and `backend/.env`.
The repository examples contain the following values:

| Environment variable | Default | Meaning |
|---|---:|---|
| `RATE_LIMIT_SESSION_REQUESTS` | `25` | Maximum accepted requests in one session window |
| `RATE_LIMIT_SESSION_WINDOW_SECONDS` | `60` | Session sliding-window duration |
| `INSTALLATION_DAILY_REQUEST_LIMIT` | `15000` | Maximum accepted session requests for the installation in one UTC day |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` | Redis connection used for counters and temporary session state |

The values must be positive integers. Pydantic settings use `gt=0` validation
for all three rate-limit values.

Example:

```dotenv
REDIS_URL=redis://127.0.0.1:6379/0
RATE_LIMIT_SESSION_REQUESTS=25
RATE_LIMIT_SESSION_WINDOW_SECONDS=60
INSTALLATION_DAILY_REQUEST_LIMIT=15000
```

Changing the environment values changes the next runtime decision. Existing
Redis session and installation counters are not rewritten when settings change.

## Atomic Redis enforcement

The implementation is [backend/app/services/rate_limit_service.py](../../backend/app/services/rate_limit_service.py).
It sends one Lua script to Redis with both keys and all limits.

The script uses Redis server time, not application-server time, for the
per-session sorted-set window. It:

1. Removes session-window entries older than the configured window.
2. Reads the installation counter for the current UTC day.
3. Rejects the request if the installation counter has reached its limit.
4. Rejects the request if the session sorted set has reached its limit.
5. Adds the request to the session sorted set.
6. Sets the session key expiry to the session-window duration.
7. Increments the installation counter.
8. Sets the installation key expiry to the remaining seconds in the UTC day
   when the counter is created.

The Lua script and Redis key reads/writes execute as one atomic Redis
operation. The application does not use separate GET, ADD, or INCREMENT calls
that could allow two concurrent requests to bypass a limit.

The Redis key operations are kept separate from PostgreSQL conversation
storage. Redis is an enforcement and temporary-state store; PostgreSQL remains
the durable source of truth.

## Request flow

The FastAPI dependency
[backend/app/api/dependencies.py](../../backend/app/api/dependencies.py)
is the enforcement point for protected SDK conversation requests:

1. `get_session_claims` verifies the SDK bearer token.
2. For an anonymous session, it confirms the session remains active in Redis.
3. `get_rate_limited_session_claims` calls the rate-limit service using the
   verified `bot_id` and `session_id`.
4. A successful check allows the route to run.
5. A failure produces a public HTTP error response and is not passed to the
   conversation service.

The limit is currently applied to:

- `POST /api/v1/conversations`
- `GET /api/v1/conversations/{conversation_id}/messages`

The route module is
[backend/app/api/v1/conversations.py](../../backend/app/api/v1/conversations.py).
Client-supplied bot IDs or external identities do not control the limiter.

For either endpoint, the limiter uses the signed session claims:

```text
bot_id:    verified by the SDK token
session_id: verified by the SDK token
```

Authenticated and anonymous session claims can use the same endpoint-level
dependency. Anonymous claims additionally require an active server-side
session.

## HTTP responses

### Limit reached

When a session or installation limit is reached, the API returns HTTP 429:

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 7
```

The normalized JSON response is:

```json
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Too many requests. Please try again later."
  }
}
```

The public error mapping is implemented in
[backend/app/core/errors.py](../../backend/app/core/errors.py). Internal
scope is kept private: clients receive the same `RATE_LIMITED` response whether
the session or installation limit caused the rejection.

`Retry-After` behavior differs by scope:

- For a session limit, it is based on the oldest active window entry.
- For the installation limit, it is the remaining seconds until midnight UTC.
- The service normalizes a minimum response value of one second.

### Redis unavailable

Redis failures fail closed. The API returns HTTP 503 rather than allowing
the request without enforcement:

```json
{
  "error": {
    "code": "SERVER_ERROR",
    "message": "An unexpected server error occurred."
  }
}
```

The implementation catches Redis errors, rejects malformed or unexpected Lua
responses, and returns a normalized `503`. Connection details and Redis
exceptions are not exposed to the client.

## Redis connection lifecycle

The shared Redis client is in
[backend/app/integrations/redis_client.py](../../backend/app/integrations/redis_client.py).

It provides:

- One process-wide cached Redis client (`get_redis_client()`, shared by rate
  limiting and session management) plus an uncached probe factory
  (`create_redis_client()`, used by `/api/v1/health`).
- `decode_responses=True` for text-based Lua results.
- A 5-second Redis connect timeout and 0.25-second Happy Eyeballs dual-stack
  fallback delay so `localhost` IPv6→IPv4 fallback does not trip false timeouts.
- A 2-second Redis socket timeout.
- A Redis health check every 30 seconds.
- Pool cleanup through the FastAPI shutdown event.

Application shutdown closes the pool only if it was already created. Shutdown
does not create an unused Redis client.

## What the daily counter means

An installation request unit is counted for each accepted session request
charged by this guardrail. It is not:

- A provider token count.
- A provider quota.
- A provider account balance.
- A provider-specific dollar or cost total.
- A billable API usage measurement.

The default 15,000 value is therefore a platform safety limit, not a copy of
an AI provider's subscription or account limit. Provider usage and cost
accounting require provider usage data and remain future work.

## Testing

The implementation is covered by mocked unit and integration tests:

- [backend/tests/unit/test_rate_limit_service.py](../../backend/tests/unit/test_rate_limit_service.py)
  verifies key construction, atomic script use, session and installation
  outcomes, Redis failure handling, and UTC midnight TTL calculation.
- [backend/tests/unit/test_redis_client.py](../../backend/tests/unit/test_redis_client.py)
  verifies connection caching, configuration, and shutdown cleanup.
- [backend/tests/unit/test_auth_dependencies.py](../../backend/tests/unit/test_auth_dependencies.py)
  verifies 429/503 dependency behavior and accepted claims.
- [backend/tests/integration/test_conversations_api.py](../../backend/tests/integration/test_conversations_api.py)
  verifies conversation creation/history behavior and normalized public
  rate-limit responses.

Observed Phase 2.12 verification:

- Focused Phase 2.12 suite: 22 passed.
- Full backend suite after the final code changes: 122 passed.
- `ruff check app tests`: passed.
- `mypy app`: passed with no issues in 39 application source files.
- `git diff --check`: passed.

The Lua script's Redis execution was not tested against Docker Redis during
the implementation turn. The automated suite used a mocked Redis client. A
live Redis Lua smoke check remains a pre-deployment validation step.

## Deployment checklist

Before production deployment:

1. Configure `REDIS_URL` for a durable, reachable Redis deployment.
2. Configure Redis authentication and TLS where required by the deployment
   environment.
3. Set and review all three platform guardrail values.
4. Run a live Lua limiter smoke test under Redis.
5. Verify 429 `Retry-After` behavior for both limit scopes.
6. Verify Redis outage behavior returns 503 and not an unprotected success.
7. Revisit guardrail values after selecting provider integration and account
   limits.

Redis downtime affects both rate limiting and anonymous-session checks. The
platform should treat Redis as required operational infrastructure rather than
as an optional cache.
