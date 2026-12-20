# Normalized API Error Contract

All application HTTP failures under `/api/v1` (and Starlette/FastAPI HTTP,
validation, size-limit, and unhandled exceptions registered on the FastAPI app)
return a shared JSON error envelope and carry request correlation headers.

## Error response envelope and OpenAPI schema

Every error response body conforms to `ErrorResponse`
([`common.py`](../../backend/app/schemas/common.py)):

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "The request is invalid."
  }
}
```

- `error.code`: one of the 13 normalized `ChatbotErrorCode` string literals
  shared across [`common.py`](../../backend/app/schemas/common.py),
  [`sdk/src/types.ts`](../../sdk/src/types.ts), and
  [`sdk/src/transport.ts`](../../sdk/src/transport.ts).
- `error.message`: non-sensitive public error message. Submitted request
  values, validation details, exception tracebacks, provider SDK errors, and
  secrets are omitted.
- **OpenAPI `422` alignment:** `register_exception_handlers()` calls
  `configure_openapi_error_responses()`
  ([`errors.py`](../../backend/app/core/errors.py)) so generated OpenAPI schemas
  advertise `#/components/schemas/ErrorResponse` for every `422` validation
  response rather than FastAPI's `HTTPValidationError` / `ValidationError`.

## Correlation and response headers

- **`X-Request-ID`:** `RequestIDMiddleware`
  ([`middleware.py`](../../backend/app/core/middleware.py)) echoes a caller's
  incoming `X-Request-ID` header only when it matches
  `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`
  ([`logging.py`](../../backend/app/core/logging.py)); missing or invalid
  values are replaced with a newly generated 32-character hexadecimal UUID4
  string. The same ID is bound into structured JSON logs, stored on
  `request.state.request_id`, attached by `_error_response()`, and returned in
  the HTTP `X-Request-ID` response header.
- **CORS exposure:** `CORSMiddleware`
  ([`main.py`](../../backend/app/main.py)) includes
  `expose_headers=["X-Request-ID", "Retry-After"]` so browser SDK callers can
  read correlation and retry-backoff headers across allowed origins.
- **Preserved error headers:** `http_exception_handler()` forwards only safe
  control headers from raised `HTTPException` instances: `WWW-Authenticate`
  (`401`), `Retry-After` (`429`, `409 MESSAGE_IN_PROGRESS`), and `Allow` (`405`).

## HTTP status to `ChatbotErrorCode` mapping

### Backend HTTP error mappings

| HTTP Status | Trigger / Source | `error.code` | Notable Headers |
|---|---|---|---|
| `400` | Bad session request or invalid `Content-Length` | `INVALID_REQUEST` | `X-Request-ID` |
| `401` | Missing/invalid login credentials, installation key, platform JWT, or SDK token | `UNAUTHORIZED` | `X-Request-ID`, `WWW-Authenticate: Bearer` |
| `401` | Expired signed SDK token (`SDKAuthHTTPException`) | `TOKEN_EXPIRED` | `X-Request-ID`, `WWW-Authenticate: Bearer` |
| `401` | Revoked or expired Redis session (`SDKAuthHTTPException`) | `SESSION_INACTIVE` | `X-Request-ID`, `WWW-Authenticate: Bearer` |
| `403` | Authenticated actor lacks permission (non-operator on KB routes; conversation-scoped token on `POST /api/v1/conversations`) | `FORBIDDEN` | `X-Request-ID` |
| `404` | Unknown path outside conversation routes, or missing bot / KB resource (`HTTPException(404)` outside `/conversations/`) | `INVALID_REQUEST` | `X-Request-ID` |
| `404` | Missing or unauthorized conversation when matched `route.path` contains `/conversations/` | `CONVERSATION_NOT_FOUND` | `X-Request-ID` |
| `405` | Disallowed HTTP method (`StarletteHTTPException`) | `INVALID_REQUEST` | `X-Request-ID`, `Allow` |
| `409` | Concurrent in-flight chat send for same conversation + `request_id` (`ChatRequestHTTPException`) | `MESSAGE_IN_PROGRESS` | `X-Request-ID`, `Retry-After: 1` |
| `409` | Reused `request_id` in same conversation with different message content (`ChatRequestHTTPException`) | `IDEMPOTENCY_CONFLICT` | `X-Request-ID` |
| `409` | Duplicate/conflicting KB document filename (`HTTPException(409)`) | `INVALID_REQUEST` | `X-Request-ID` |
| `413` | Non-upload request over `64 KiB` (`RequestBodySizeLimitMiddleware`) or KB upload exceeding limit | `INVALID_REQUEST` | `X-Request-ID` |
| `422` | FastAPI/Pydantic request validation failure (`RequestValidationError`), malformed KB multipart payload, or KB limits (`HTTPException(422)`) | `INVALID_REQUEST` | `X-Request-ID` |
| `429` | Login or session/daily rate-limit threshold exceeded | `RATE_LIMITED` | `X-Request-ID`, `Retry-After` |
| `500` | Unhandled application exception (details suppressed; logs exception type name only) | `SERVER_ERROR` | `X-Request-ID` |
| `502` | AI or embedding provider failure (`AIProviderError`) | `AI_PROVIDER_ERROR` | `X-Request-ID` |
| `503` | Backing service unavailable (Redis rate-limit/session store or `/api/v1/health` readiness failure) | `SERVER_ERROR` | `X-Request-ID` |

### Complete `ChatbotErrorCode` inventory (`backend` + `@chatbot-platform/sdk`)

All 13 codes below are declared identically in
[`backend/app/schemas/common.py`](../../backend/app/schemas/common.py),
[`sdk/src/types.ts`](../../sdk/src/types.ts), and
[`sdk/src/transport.ts`](../../sdk/src/transport.ts):

| Code | Origin | Meaning |
|---|---|---|
| `NETWORK_ERROR` | SDK client (`transport.ts`) | Network failure, aborted/timed-out request (`AbortError`), or HTTP `408` without an `ErrorResponse` JSON body |
| `INVALID_MESSAGE` | SDK client (`client.ts`) | Client-side validation failure (message not between `1` and `4,000` characters) |
| `INVALID_REQUEST` | Backend API / SDK client | Validation error (`422`), bad/oversized request (`400`/`413`), non-conversation `404`/`409`, SDK lifecycle state errors |
| `UNAUTHORIZED` | Backend API / SDK `401` fallback | Missing, invalid, or rejected credentials |
| `TOKEN_EXPIRED` | Backend API (`SDKAuthHTTPException`) | Signed SDK token expired (`ApiClient` refreshes once when eligible via `token_provider`) |
| `SESSION_INACTIVE` | Backend API (`SDKAuthHTTPException`) | Server-side SDK session is revoked or expired |
| `FORBIDDEN` | Backend API / SDK `403` fallback | Caller lacks permission or token scope prevents action |
| `CONVERSATION_NOT_FOUND` | Backend API / SDK `404` fallback | Requested conversation does not exist or belongs to another actor |
| `MESSAGE_IN_PROGRESS` | Backend API (`ChatRequestHTTPException`) | Prior send with the same `request_id` is still running (`Retry-After: 1`) |
| `IDEMPOTENCY_CONFLICT` | Backend API (`ChatRequestHTTPException`) | Reused `request_id` with different content in the same conversation |
| `RATE_LIMITED` | Backend API / SDK `429` fallback | Login or session/daily quota exceeded (`Retry-After`) |
| `AI_PROVIDER_ERROR` | Backend API (`AIProviderError`) | Upstream LLM or embedding provider call failed |
| `SERVER_ERROR` | Backend API / SDK `5xx` fallback | Unexpected `500` server error or `503` service/store unavailability |

When an intermediary or reverse proxy returns a non-JSON error payload,
`ApiClient` maps HTTP statuses with `fallbackErrorCode(status)`
([`sdk/src/transport.ts`](../../sdk/src/transport.ts)): `401 -> UNAUTHORIZED`,
`403 -> FORBIDDEN`, `404 -> CONVERSATION_NOT_FOUND`, `408 -> NETWORK_ERROR`,
`429 -> RATE_LIMITED`, `>= 500 -> SERVER_ERROR`, and all other statuses to
`INVALID_REQUEST`.

## Regression checks

[`backend/tests/integration/test_errors.py`](../../backend/tests/integration/test_errors.py)
verifies OpenAPI `422` schema alignment against `ErrorResponse`, runtime
`ErrorResponse` validation across validation/auth/conflict/provider failures,
`X-Request-ID` propagation, and synchronization between `ChatbotErrorCode` in
Python and TypeScript.
