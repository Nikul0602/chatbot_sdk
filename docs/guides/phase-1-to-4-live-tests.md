# Phase 1–4 live acceptance tests

These opt-in runners use a running FastAPI HTTP server, real PostgreSQL/pgvector,
real Redis, and the SDK's TypeScript source bundled for Node. Only LLM and
embedding provider boundaries use deterministic test doubles. They require no
provider credentials and make no paid API calls. Ordinary pytest/Vitest discovery
does not execute these runners.

The temporary Linux Python container also avoids Windows Application Control
restrictions on Psycopg DLLs. It is a verification environment, not a deployment
artifact. Use a fresh disposable database and a dedicated Redis container; never
point these scripts at application data. The Python runner rejects database names
without the `chatbot_live_test_` prefix and Redis URLs without the dedicated
container name.

Run the following from the repository root in PowerShell with Docker running.
Commands assume the default Compose project/network name `sdk` and the existing
repository virtual environment with Node in `venv/Scripts`.

```powershell
docker compose up -d postgres redis
docker compose ps
docker compose exec -T postgres pg_isready -U postgres -d chatbot
docker compose exec -T redis redis-cli ping
docker pull python:3.12-slim

# Use a new name for each acceptance run. Save it for the cleanup command.
$liveTestDatabase = 'chatbot_live_test_' + [guid]::NewGuid().ToString('N')
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres -d postgres -c "CREATE DATABASE $liveTestDatabase TEMPLATE template0;"
docker run --detach --rm --name sdk-live-test-redis --network sdk_default redis:7

# Every credential below is a fake test fixture, separate from deployment secrets.
$liveTestDockerArgs = @(
  'run', '--detach', '--name', 'sdk-live-test-python',
  '--network', 'sdk_default', '--publish', '127.0.0.1:18080:18080',
  '--volume', "${PWD}:/workspace", '--workdir', '/workspace/backend',
  '--env', 'CHATBOT_LIVE_TESTS=1',
  '--env', "DATABASE_URL=postgresql+psycopg://postgres:postgres@postgres:5432/$liveTestDatabase",
  '--env', 'REDIS_URL=redis://sdk-live-test-redis:6379/0',
  '--env', 'OPERATOR_EMAIL=live-test@example.com',
  '--env', 'OPERATOR_BOOTSTRAP_PASSWORD=live-test-password-only',
  '--env', 'INSTALLATION_API_KEY=live-test-installation-key-0000000000000000',
  '--env', 'JWT_SECRET=live-test-platform-secret-0000000000000000',
  '--env', 'SESSION_TOKEN_SECRET=live-test-session-secret-00000000000000000',
  '--env', 'ALLOWED_ORIGINS=["http://localhost:3000"]',
  '--env', 'RATE_LIMIT_SESSION_REQUESTS=30',
  '--env', 'INSTALLATION_DAILY_REQUEST_LIMIT=1000',
  '--env', 'OPENAI_API_KEY=fake-live-test-key',
  '--env', 'GEMINI_API_KEY=fake-live-test-key',
  '--env', 'ANTHROPIC_API_KEY=fake-live-test-key',
  '--env', 'OPENROUTER_API_KEY=fake-live-test-key',
  'python:3.12-slim', 'tail', '-f', '/dev/null'
)
docker @liveTestDockerArgs
docker exec sdk-live-test-python python -m pip install --disable-pip-version-check '/workspace/backend[dev]'

# Mocked automated checks; these do not issue provider calls.
docker exec sdk-live-test-python python -m pytest -p no:cacheprovider --basetemp /tmp/chatbot-pytest -q
docker exec sdk-live-test-python python -m ruff check app tests
docker exec sdk-live-test-python python -m mypy --no-incremental --config-file pyproject.toml app
docker exec sdk-live-test-python python -m pip check

docker exec sdk-live-test-python python -m alembic upgrade head
docker exec sdk-live-test-python python -m alembic current
docker exec --detach sdk-live-test-python python tests/live/phase_1_to_4.py serve

# Wait for HTTP 200 before running the acceptance checks.
Invoke-RestMethod http://127.0.0.1:18080/api/v1/health
docker exec sdk-live-test-python python tests/live/phase_1_to_4.py check

Push-Location sdk
& ../venv/Scripts/node.exe node_modules/typescript/bin/tsc --noEmit
& ../venv/Scripts/node.exe node_modules/vitest/vitest.mjs run
& ../venv/Scripts/node.exe node_modules/tsup/dist/cli-default.js
& ../venv/Scripts/node.exe node_modules/esbuild/bin/esbuild tests/live/phase_4.mjs --bundle --platform=node --format=esm --outfile=node_modules/.cache/phase4-live.mjs
$env:CHATBOT_LIVE_TESTS = '1'
try {
  & ../venv/Scripts/node.exe node_modules/.cache/phase4-live.mjs
  $liveTestExitCode = $LASTEXITCODE
} finally {
  Remove-Item Env:CHATBOT_LIVE_TESTS
  Pop-Location
}
if ($liveTestExitCode -ne 0) { throw 'SDK live acceptance failed.' }
```

Run the backend acceptance runner once on the fresh fixture database, then the
SDK runner. Expected output is ten passing backend groups and six passing SDK
groups. They cover migrations/bootstrap, authorization/isolation, KB management
and retrieval, chat/history persistence, error sanitization, message/body limits,
refresh/resumption/revocation/cleanup, atomic rate limits, and SDK state/events.

After capturing results, remove only the resources created by this run. The
Compose PostgreSQL/Redis services and existing application database stay intact.

```powershell
docker rm --force sdk-live-test-python
docker stop sdk-live-test-redis
if ($liveTestDatabase -notmatch '^chatbot_live_test_[a-f0-9]{32}$') {
  throw 'Unexpected test database name; inspect it before cleanup.'
}
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres -d postgres -c "DROP DATABASE $liveTestDatabase;"
docker compose ps
```

The existing PostgreSQL volume may report a collation-version mismatch after an
image/library change. Record it separately; these commands do not rebuild or
modify the existing database's collation metadata.

## Phase 5 browser acceptance

For Phase 5, prepare a fresh disposable stack with the same commands through
the HTTP health check. Then run the widget test in Chrome. Playwright starts
the host fixture on port 3000. The test mounts the widget, sends messages over
HTTP to FastAPI on port 18080, checks that a provider
failure preserves the draft, ends the anonymous session, and restores the
authenticated transcript in a new widget. The backend still uses the fake
generation and embedding providers.

If port 18080 is already in use, publish the test container on another
loopback port and set `CHATBOT_LIVE_PORT` to that host port before running
Playwright. The server still listens on container port 18080.

```powershell
Push-Location sdk
$env:CHATBOT_LIVE_TESTS = '1'
$env:PLAYWRIGHT_CHANNEL = 'chrome'
try {
  & ../venv/Scripts/node.exe node_modules/@playwright/test/cli.js test --config playwright.live.config.mjs
  if ($LASTEXITCODE -ne 0) { throw 'Phase 5 browser acceptance failed.' }
} finally {
  Remove-Item Env:CHATBOT_LIVE_TESTS, Env:PLAYWRIGHT_CHANNEL
  Pop-Location
}
```

Verify persistence in PostgreSQL before running the cleanup commands above.
The expected result `0|1|2|1` represents zero anonymous conversations, one
saved authenticated conversation, two messages, and one chat request.

```powershell
docker compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U postgres -d $liveTestDatabase -Atc "SELECT (SELECT count(*) FROM conversations WHERE external_session_id IS NOT NULL), (SELECT count(*) FROM conversations WHERE external_user_id = 'phase-5-visitor'), (SELECT count(*) FROM messages), (SELECT count(*) FROM chat_requests);"
```
