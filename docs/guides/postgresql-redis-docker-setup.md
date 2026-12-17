# Connect PostgreSQL and Redis with Docker

For an API that runs migrations automatically, use
`docker compose up -d --build --wait api` after configuring the root `.env`.
For the complete demo use [the four-service setup](local-development-commands.md).
Both profiles use container service names for PostgreSQL and Redis internally.

This guide starts the repository's local PostgreSQL and Redis services,
configures the FastAPI backend to reach them, applies the database migrations,
and verifies the real connections. Mock-based tests do not establish these
connections.

The commands below use Windows PowerShell and the repository root as the
working directory unless a step says otherwise.

## 1. Install and start Docker Desktop

Install Docker Desktop for Windows using [Docker's current Windows
instructions](https://docs.docker.com/desktop/setup/install/windows-install/).
Check that your Windows version, virtualization settings, and WSL 2 setup meet
the current requirements listed there. Start Docker Desktop and wait until its
engine is running.

From PowerShell at the repository root, verify the CLI and engine:

```powershell
docker --version
docker compose version
docker info
```

If `docker info` cannot connect to the engine, open Docker Desktop and wait for
startup to finish before continuing.

## 2. Configure the backend environment

The settings loader reads `.env` from the repository root and `backend/.env`.
For this local setup, use the root `.env` and avoid conflicting duplicate
database or Redis values in `backend/.env`.

Create the root file from the repository's [`.env.example`](../../.env.example)
only when it does not already exist:

```powershell
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
```

If `.env` already exists, edit it in place; do not overwrite it. Confirm these
two local connection values match the services in
[`docker-compose.yml`](../../docker-compose.yml):

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:5432/chatbot
REDIS_URL=redis://127.0.0.1:6379/0
```

Using `127.0.0.1` avoids Windows IPv6 (`::1`) fallback delays because
[`docker-compose.yml`](../../docker-compose.yml) binds both ports to IPv4
loopback only.

These credentials are for local development only. The Compose file binds both
service ports to the local machine. Do not reuse its PostgreSQL password in a
deployed environment, commit `.env`, or paste its contents into chat.

The backend also requires `JWT_SECRET` and `SESSION_TOKEN_SECRET` to be at least
32 characters. Set them to different random values in `.env`. You can generate a
value locally with this command and run it separately for each secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

AI-provider keys are not needed to verify PostgreSQL or Redis.
Before first API startup, set `OPERATOR_EMAIL` and uncomment and set
`OPERATOR_BOOTSTRAP_PASSWORD`. Configure a separate `INSTALLATION_API_KEY`
for the trusted demo server and include both demo origins in `ALLOWED_ORIGINS`.
See [operator setup](phase-2.11-operator-setup.md).

## 3. Start the services

Run this from the repository root:

```powershell
docker compose up -d --wait postgres redis
docker compose ps
```

Compose creates and starts the two services in the repository's
[`docker-compose.yml`](../../docker-compose.yml). Wait for both health checks to
report healthy. See the [Docker Compose `up` command reference](https://docs.docker.com/reference/cli/docker/compose/up/).

## 4. Check each service from inside its container

PostgreSQL should report that it is accepting connections:

```powershell
docker compose exec postgres pg_isready -U postgres -d chatbot
```

Redis should return `PONG`:

```powershell
docker compose exec redis redis-cli ping
```

If either command fails, inspect the service logs:

```powershell
docker compose logs --tail 50 postgres redis
```

## 5. Apply and inspect the database migrations

The backend migrations use `DATABASE_URL` from `.env`. Run Alembic from the
repository root with the Python environment where the backend dependencies are
installed. For the repository-root `venv`:

```powershell
.\venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
.\venv\Scripts\python.exe -m alembic -c backend\alembic.ini current
```

If your virtual environment is in a different location, use its Python
executable in place of `.\venv\Scripts\python.exe`. The current migration
should be `20261211_04 (head)`. List the tables created in PostgreSQL:

```powershell
docker compose exec postgres psql -U postgres -d chatbot -c "\dt"
```

The list should include seven application tables, including `chat_requests`,
plus `alembic_version`.

## 6. Verify connections through FastAPI

Start the backend in a second PowerShell window. The command below assumes the
repository-root `venv`:

```powershell
Set-Location backend
..\venv\Scripts\python.exe -m app
```

To enable auto-reload during development, append `--reload` (or invoke Uvicorn
directly with `--loop app.main:create_event_loop` when running on Windows
without `--reload`):

```powershell
Set-Location backend
..\venv\Scripts\python.exe -m app --reload
```

`python -m app` automatically selects `app.main:create_event_loop`
(`SelectorEventLoop`) on Windows so Psycopg's async PostgreSQL driver works
with or without `--reload`.

From another window, request the health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

Expected response:

```text
status
------
ok
```

This endpoint runs a lightweight query against PostgreSQL and sends a `PING` to
Redis. A successful response confirms the running backend can reach both
services. Apply migrations before starting FastAPI because application startup
uses the database tables.

## Troubleshooting

- **Docker cannot connect to the engine:** start Docker Desktop and wait until
  it reports that the engine is running.
- **A service fails to start because a port is occupied:** check whether another
  PostgreSQL or Redis process is using port `5432` or `6379`. If you change a
  host port in Compose, update the matching URL in `.env` too.
- **Alembic reports a connection error:** confirm Compose reports PostgreSQL
  healthy and that `.env` uses the local PostgreSQL URL shown above.
- **The health endpoint returns HTTP 503:** run both container-level checks in
  Step 4, then confirm the backend loaded the intended `.env` values. Do not
  post those values in logs or chat.
- **FastAPI fails because a table is missing:** apply the migrations in Step 5
  before starting the backend.

## Stop the services

Stop the host API first. If running the container API or demo, use
`docker compose --profile demo stop` to stop the full stack and retain the
database. For the data services alone use the following command.

```powershell
docker compose stop postgres redis
```

Do not add `-v` to a Compose removal command unless you intentionally want to
delete the local PostgreSQL data volume.

## Readiness checklist

- `docker compose ps` shows PostgreSQL and Redis healthy.
- `pg_isready` accepts a connection and Redis returns `PONG`.
- Alembic reports the database at the current migration head.
- `GET /api/v1/health` returns `{"status":"ok"}` from the running backend.

Record live readiness only after these real-service checks succeed. The
repository's current readiness gate is tracked in
[`docs/agent-context/STATUS.md`](../agent-context/STATUS.md).
