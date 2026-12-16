# Windows Local Development Troubleshooting (Uvicorn, Psycopg, and Redis)

## When Windows blocks a Psycopg DLL

If Application Control blocks the native driver, changing the event loop
will leave that restriction in place. Use the [Docker setup](local-development-commands.md)
with a configured root `.env`. From the repository root run the following.

```powershell
docker compose up -d --build --wait api
docker compose --profile api ps
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/health'
```

The API runs in Linux and applies migrations before startup. Use `demo` as
the build target to include the browser app. The remaining sections address
a backend running directly on Windows.

## 1. `psycopg.InterfaceError: Psycopg cannot use the 'ProactorEventLoop'`

### Symptom

Starting Uvicorn on Windows with its default `--loop auto` and without `--reload` (or `workers > 1`) fails during application startup (`startup_service`) with:

```text
psycopg.InterfaceError: Psycopg cannot use the 'ProactorEventLoop' to run in async mode.
Please use a compatible event loop, for instance by running
'asyncio.run(..., loop_factory=asyncio.SelectorEventLoop(selectors.SelectSelector()))'
```

### Cause

On Windows, Uvicorn's `asyncio_loop_factory(use_subprocess=False)` selects `ProactorEventLoop` when `--reload` is omitted and `workers == 1`, and `Server.run` passes that `loop_factory` directly to `asyncio.run(...)`. Psycopg async mode does not support `ProactorEventLoop`.

### Resolution

1. **Use the backend entry point** (`backend/app/__main__.py`), which defaults `--loop` to `app.main:create_event_loop` (`SelectorEventLoop` on Windows) so both non-reload and `--reload` runs work:

   ```powershell
   Set-Location backend
   ..\venv\Scripts\python.exe -m app --host 127.0.0.1 --port 8000
   ```

   Or with auto-reload during development:

   ```powershell
   Set-Location backend
   ..\venv\Scripts\python.exe -m app --host 127.0.0.1 --port 8000 --reload
   ```

2. **Or pass `--loop` explicitly to Uvicorn** when invoking `uvicorn` directly without `--reload`:

   ```powershell
   Set-Location backend
   ..\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --loop app.main:create_event_loop
   ```

---

## 2. `SessionStoreUnavailable` / `503 Service Unavailable` while `GET /api/v1/health` returns `200 OK`

### Historical Symptom & Cause

Before the Redis client unification fix:

1. Docker Compose binds PostgreSQL and Redis to IPv4 loopback only (`127.0.0.1:5432`, `127.0.0.1:6379`).
2. On Windows, `localhost` resolves to IPv6 (`::1`) first, and a sequential IPv6 connection failure takes ~2 seconds before falling back to `127.0.0.1`.
3. `auth_service.py` previously opened and closed a fresh unpooled `Redis.from_url(...)` per request with `socket_connect_timeout=2.0`, and `redis_client.py` also used `socket_connect_timeout=2.0` without Happy Eyeballs, causing `redis.exceptions.TimeoutError` (`503 Service Unavailable` and `Anonymous session cleanup failed (SessionStoreUnavailable)`).
4. `app/api/v1/health.py` (`_check_redis()`) used `Redis.from_url(...)` with no connect timeout, so it waited out the fallback and returned `200 OK` even while session/rate-limit calls returned `503`.

### Resolution

1. **Code-level fixes in `app/integrations/redis_client.py`, `app/services/auth_service.py`, and `app/api/v1/health.py`:**
   - `auth_service.py` now shares the process-wide `get_redis_client()` connection pool instead of creating/closing a new Redis client on every call.
   - `redis_client.py` uses `socket_connect_timeout=5.0`, `socket_timeout=2.0`, and a `0.25s` Happy Eyeballs dual-stack fallback delay so `localhost` fails over cleanly to `127.0.0.1`.
   - `/api/v1/health` (`_check_redis()`) now uses `create_redis_client()` so health checks share the exact same timeouts and connection behavior as runtime endpoints.

2. **Recommended local `.env` setting (avoids even the 250ms dual-stack fallback):**

   ```env
   DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:5432/chatbot
   REDIS_URL=redis://127.0.0.1:6379/0
   ```

3. **Fully restart the server after editing `.env`:** `get_settings()`, `get_engine()`, `get_session_factory()`, and `get_redis_client()` cache configuration/pools in memory with `@lru_cache`, and `uvicorn --reload` only watches Python files, not `.env`.
