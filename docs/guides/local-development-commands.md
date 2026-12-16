# Run the project locally with PowerShell

Run each block from the repository root in PowerShell 7.4 or later. Docker
Compose can run the whole application without Python, Node.js or npm on
the host. Choose the services you need.

| Goal | Start command | Host requirements |
|---|---|---|
| Try the complete demo | `docker compose up -d --build --wait demo` | Docker and a browser |
| Edit the SDK or demo against the container API | `docker compose up -d --build --wait api` | Docker, Node.js 24+ and npm |
| Edit the backend on the host | `docker compose up -d --wait postgres redis` | Docker and Python 3.12+ |

## Configure local settings

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

Edit the root `.env` using the [configuration checklist](../../README.md#1-configure-environment-variables).
Keep the loopback database and Redis URLs. Set `OPERATOR_EMAIL`, uncomment
`OPERATOR_BOOTSTRAP_PASSWORD` for first startup and set independent random
values of at least 32 characters for `JWT_SECRET`, `SESSION_TOKEN_SECRET`
and `INSTALLATION_API_KEY`. Include both loopback origins in `ALLOWED_ORIGINS`.

For local testing without provider credentials set `DEMO_REPLIES=true`.
This affects every chat with `DEMO_BOT_ID`, which defaults to the startup
bot. It skips knowledge retrieval, embeddings and model calls for those
replies. To test normal generation, configure the backend provider and set
`DEMO_REPLIES=false`. Provider calls may incur charges.

## Start and check the Docker demo

Free host ports 5432, 6379, 8000 and 5173 before starting. If the same
Compose project already runs the data services, Compose reuses them.
The API automatically migrates the local database on startup.

```powershell
docker compose up -d --build --wait demo
docker compose --profile demo ps
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/health'
```

Expect four healthy services and a health response with `status` equal to
`ok`. Visit [localhost](http://localhost:5173) or
[127.0.0.1](http://127.0.0.1:5173). In sample mode, send `hello` and
expect `Hello! How can I help you?`. **End chat** deletes the anonymous
conversation. Reload for a new visit.

The Vite server handles `POST /demo/session` and reads the installation key
from a Compose secret. It contacts `http://api:8000` inside Docker. Browser
requests use `http://127.0.0.1:8000`. Keep secrets out of `VITE_*` variables.

- Inspect startup failures with `docker compose logs --tail 50 api demo`.
- Rebuild after source changes with the start command above.
- After editing `.env` on a running stack, use
  `docker compose up -d --force-recreate --no-deps --wait api demo`.
  Omit `demo` if only the API runs in Docker.
- Stop the stack with `docker compose --profile demo stop`. The PostgreSQL
  volume remains available.

## Run FastAPI on the host

Start only the data services as shown in the table. Activate a Python 3.12+
virtual environment. If needed, create one with `py -3.12 -m venv venv` and
activate it with `.\venv\Scripts\Activate.ps1`. Stop any container API first.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $true
    Push-Location backend
    try {
        python -m pip install -c constraints.txt -e ".[dev]"
        python -m alembic upgrade head
        python -m alembic current
        python -m app --host 127.0.0.1 --port 8000
    } finally {
        Pop-Location
    }
}
```

The current revision is `20261211_04`. Keep this terminal open. Use the
[Windows troubleshooting guide](windows-uvicorn-redis-troubleshooting.md)
for host driver or event loop errors.

## Run the demo on the host

With either backend running, open a second terminal at the repository root.
Stop any container demo on port 5173. Build the SDK before installing the
demo's local package dependency.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $true
    Push-Location sdk
    try {
        npm.cmd ci
        npm.cmd run build
        Set-Location ../demo
        npm.cmd ci
        npm.cmd run dev
    } finally {
        Pop-Location
    }
}
```

The host reads the root `.env`. Process variables take precedence. Restart
Vite after settings changes. `DEMO_API_ENDPOINT` accepts a loopback API
origin without `/api/v1`. Use Ctrl+C to stop host processes.

## Run routine checks

Use the activated backend environment and the installed npm packages from
the steps above. Stop host Vite before rebuilding. Each block stops on the
first failed command. These checks use test doubles for external providers.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $true
    Push-Location backend
    try {
        python -m ruff check app tests
        python -m mypy app
        python -m pytest -q
    } finally {
        Pop-Location
    }
}
```

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $true
    Push-Location sdk
    try {
        npm.cmd run typecheck
        npm.cmd test
        npm.cmd run build
        npm.cmd run test:package
        Set-Location ../demo
        npm.cmd test
        npm.cmd run build
    } finally {
        Pop-Location
    }
}
```

For widget tests, run `npm.cmd exec playwright install chromium` and then
`npm.cmd run test:widget` in `sdk/`. The separate [live acceptance guide](phase-1-to-4-live-tests.md)
uses disposable test data and deterministic providers.
