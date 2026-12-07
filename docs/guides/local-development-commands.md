# Run the current project locally

These commands are for PowerShell. Activate the repository-root `venv` in each
terminal before running any project command. The venv activation also adds the
Node.js and npm installed in that venv to `PATH`.

The backend loads settings from the repository-root `.env`. Preserve an
existing `.env`; for a fresh checkout that does not have one, copy
`.env.example` once and configure its values. On a fresh database, configure
`OPERATOR_BOOTSTRAP_PASSWORD` before the first backend startup. Chat requests
require `OPENAI_API_KEY` and `OPENAI_MODEL`; if the bot has indexed
knowledge-base documents, configure the matching embedding provider settings
as well.

## 1. Start PostgreSQL and Redis, then apply migrations

In a PowerShell terminal:

```powershell
& "D:\Nikul\Project\SDK\venv\Scripts\Activate.ps1"
Set-Location "D:\Nikul\Project\SDK"

docker compose up -d postgres redis
docker compose ps
python -m alembic -c backend\alembic.ini upgrade head
```

Wait until both services report healthy before continuing.

## 2. Start the backend

Open a second PowerShell terminal:

```powershell
& "D:\Nikul\Project\SDK\venv\Scripts\Activate.ps1"
Set-Location "D:\Nikul\Project\SDK\backend"

python -m app --host 127.0.0.1 --port 8000
```

Keep this terminal open while using the API.

## 3. Check the backend

In another PowerShell terminal:

```powershell
& "D:\Nikul\Project\SDK\venv\Scripts\Activate.ps1"
Set-Location "D:\Nikul\Project\SDK"

Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health"
Start-Process "http://127.0.0.1:8000/docs"
```

The health endpoint should return `status: ok`. The API documentation opens at
`http://127.0.0.1:8000/docs`.

## 4. Run backend tests

In a separate PowerShell terminal:

```powershell
& "D:\Nikul\Project\SDK\venv\Scripts\Activate.ps1"
Set-Location "D:\Nikul\Project\SDK\backend"

python -m pytest -q
```

The latest user-run result was `212 passed`. Windows may still notify that
Smart App Control blocked Coverage.py's native tracer; Coverage.py falls back
to its Python tracer, so the tests can still pass.

## 5. Check the SDK

In a separate PowerShell terminal:

```powershell
& "D:\Nikul\Project\SDK\venv\Scripts\Activate.ps1"
Set-Location "D:\Nikul\Project\SDK\sdk"

# Run this only if SDK dependencies are missing:
npm.cmd install --no-package-lock

npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

Type checking passes. Smart App Control currently blocks Rollup's native
`.node` module, so `npm test` and `npm run build` cannot start in this Windows
environment. Phase 4.1 currently provides an SDK API client; the demo UI is not
implemented yet.

## 6. Stop PostgreSQL and Redis

When finished, in any PowerShell terminal:

```powershell
& "D:\Nikul\Project\SDK\venv\Scripts\Activate.ps1"
Set-Location "D:\Nikul\Project\SDK"

docker compose stop postgres redis
```
