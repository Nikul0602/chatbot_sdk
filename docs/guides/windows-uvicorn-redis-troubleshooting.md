# Windows Local Development Troubleshooting (Uvicorn, Psycopg, and Redis)

This guide documents two Windows-specific issues when running the FastAPI backend locally against Dockerized PostgreSQL and Redis, along with their verified fixes.

---

## 1. `psycopg.InterfaceError: Psycopg cannot use the 'ProactorEventLoop'`

### Symptom

Starting Uvicorn without `--reload` on Windows fails during application startup (`startup_service`) with:

```text
psycopg.InterfaceError: Psycopg cannot use the 'ProactorEventLoop' to run in async mode.
Please use a compatible event loop, for instance by running
'asyncio.run(..., loop_factory=asyncio.SelectorEventLoop(selectors.SelectSelector()))'
```

### Cause

On Windows, Python's default asyncio event loop is `ProactorEventLoop`, which `psycopg` async mode does not support. Running Uvicorn without `--reload` selects `ProactorEventLoop`.

### Fix

Start Uvicorn with `--reload` for local Windows development:

```powershell
Set-Location backend
..\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

---

## 2. `SessionStoreUnavailable` / `503 Service Unavailable` while `GET /api/v1/health` returns `200 OK`

### Symptom

- `GET /api/v1/health` returns `200 OK` (`{"status": "ok"}`).
- Background cleanup logs `Anonymous session cleanup failed (SessionStoreUnavailable)`.
- `POST /api/v1/auth/session_token` (or other Redis-backed session/rate-limit operations) returns `503 Service Unavailable`.

### Cause

1. Docker Compose binds Redis to IPv4 only (`127.0.0.1:6379->6379/tcp`).
2. On Windows, `localhost` resolves to IPv6 (`::1`) first, and the failed IPv6 connection attempt takes ~2 seconds before falling back to `127.0.0.1`.
3. `app/services/auth_service.py` (`_open_redis()`) and `app/integrations/redis_client.py` (`get_redis_client()`) configure `socket_connect_timeout=2.0`, so `redis.asyncio` raises `redis.exceptions.TimeoutError: Timeout connecting to server` before the fallback to `127.0.0.1` completes.
4. `app/api/v1/health.py` (`_check_redis()`) does not set `socket_connect_timeout`, so it waits out the IPv6 fallback and succeeds.

### Fix

1. Set `REDIS_URL` to use `127.0.0.1` instead of `localhost` in `.env`:

   ```env
   REDIS_URL=redis://127.0.0.1:6379/0
   ```

2. **Fully restart Uvicorn** (`Ctrl+C`, then start again). `get_settings()` caches settings in memory with `@lru_cache`, and `uvicorn --reload` only watches Python files, not `.env`.
