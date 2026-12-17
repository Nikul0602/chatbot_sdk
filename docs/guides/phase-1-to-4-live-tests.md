# Live acceptance tests for Phases 1–6

Choose **one** flow per fresh fixture. Prepare the stack, run the relevant
section, then clean up in the same terminal. Use [local development commands](local-development-commands.md)
to try the regular application instead.

| Flow | Scope | Requirements |
|---|---|---|
| Phases 1–4 | Backend HTTP and headless SDK | See the schema blocker below |
| Phase 5 | Browser widget | Chrome and free port 3000 |
| Phase 6 | Built demo and token exchange | Chrome and free port 5173 |

> [!WARNING]
> The [Phase 1–4 backend check](../../backend/tests/live/phase_1_to_4.py#L182)
> expects revision `20261203_03` and seven public tables. A fresh migration
> now reaches `20261211_04` and eight tables including `chat_requests` and
> `alembic_version`. The check will stop before the SDK runner. Keep the
> current schema and update the assertions before rerunning that section.
> The [December 9 report](../reports/PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md)
> records the earlier schema. Phases 5 and 6 use `serve` independently of `check`.

These opt-in runners use a FastAPI HTTP server, PostgreSQL/pgvector and
Redis. The server forces `DEMO_REPLIES=false` and supplies deterministic
generation and embedding doubles. No live AI credentials are required.
Ordinary pytest and Vitest discovery excludes these acceptance runners.

The temporary Linux Python container also avoids Windows Application Control
restrictions on Psycopg DLLs. It is a verification environment, not a deployment
artifact. Use a fresh disposable database and a dedicated Redis container; never
point these scripts at application data. The Python runner rejects database names
without the `chatbot_live_test_` prefix and Redis URLs without the dedicated
container name.

Run the following from the repository root in PowerShell 7.4 or later with
Docker running. Put Node.js 24+ and npm on `PATH`. If installed in the
repository virtual environment, run `.\venv\Scripts\Activate.ps1` first.
The setup reads the Compose network name from the project configuration.
Run each block as a unit. A failed command stops its block. If setup or a check
fails, use the cleanup block before starting a new run.

## Prepare a disposable stack

```powershell
$liveTestId = [guid]::NewGuid().ToString('N')
$liveTestDatabase = "chatbot_live_test_$liveTestId"
$liveTestPython = "sdk-live-test-python-$liveTestId"
$liveTestRedis = "sdk-live-test-redis-$liveTestId"
$liveTestPort = 18080 # Choose another free loopback port if needed.

& {
  $ErrorActionPreference = 'Stop'
  $PSNativeCommandUseErrorActionPreference = $true

  $liveNetwork = (docker compose config --format json | ConvertFrom-Json).networks.default.name
  if (-not $liveNetwork) { throw 'Missing Compose default network' }
  docker compose up -d --wait postgres redis
  docker compose ps
  docker compose exec -T postgres pg_isready -U postgres -d chatbot
  docker compose exec -T redis redis-cli ping
  docker pull python:3.12-slim
  docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres -d postgres -c "CREATE DATABASE $liveTestDatabase TEMPLATE template0;"
  docker run --detach --rm --name $liveTestRedis --network $liveNetwork redis:7

  # The runner uses fake credentials and deterministic providers.
  $liveTestDockerArgs = @(
    'run', '--detach', '--name', $liveTestPython,
    '--network', $liveNetwork, '--publish', "127.0.0.1:${liveTestPort}:18080",
    '--volume', "${PWD}:/workspace", '--workdir', '/workspace/backend',
    '--env', 'CHATBOT_LIVE_TESTS=1',
    '--env', "DATABASE_URL=postgresql+psycopg://postgres:postgres@postgres:5432/$liveTestDatabase",
    '--env', "REDIS_URL=redis://${liveTestRedis}:6379/0",
    '--env', 'OPERATOR_EMAIL=live-test@example.com',
    '--env', 'OPERATOR_BOOTSTRAP_PASSWORD=live-test-password-only',
    '--env', 'INSTALLATION_API_KEY=live-test-installation-key-0000000000000000',
    '--env', 'JWT_SECRET=live-test-platform-secret-0000000000000000',
    '--env', 'SESSION_TOKEN_SECRET=live-test-session-secret-00000000000000000',
    '--env', 'ALLOWED_ORIGINS=["http://localhost:3000","http://localhost:5173","http://127.0.0.1:5173"]',
    '--env', 'RATE_LIMIT_SESSION_REQUESTS=30',
    '--env', 'INSTALLATION_DAILY_REQUEST_LIMIT=1000',
    '--env', 'OPENAI_API_KEY=fake-live-test-key',
    '--env', 'GEMINI_API_KEY=fake-live-test-key',
    '--env', 'ANTHROPIC_API_KEY=fake-live-test-key',
    '--env', 'OPENROUTER_API_KEY=fake-live-test-key',
    'python:3.12-slim', 'tail', '-f', '/dev/null'
  )
  docker @liveTestDockerArgs
  docker exec $liveTestPython python -m pip install --disable-pip-version-check -c constraints.txt '/workspace/backend[dev]'
  docker exec $liveTestPython python -m alembic upgrade head
  docker exec $liveTestPython python -m alembic current
  docker exec --detach $liveTestPython python tests/live/phase_1_to_4.py serve

  $liveHealthUrl = "http://127.0.0.1:$liveTestPort/api/v1/health"
  $liveDeadline = (Get-Date).AddSeconds(30)
  while ($true) {
    try {
      if ((Invoke-RestMethod $liveHealthUrl -TimeoutSec 2).status -eq 'ok') { break }
    } catch {
      if ((Get-Date) -ge $liveDeadline) { throw }
    }
    if ((Get-Date) -ge $liveDeadline) { throw 'The acceptance API did not become ready.' }
    Start-Sleep -Seconds 1
  }
}
```

## Run the Phase 1–4 checks

This section is blocked by the schema assertions described above.

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $PSNativeCommandUseErrorActionPreference = $true

  docker exec $liveTestPython python -m pytest -p no:cacheprovider --basetemp /tmp/chatbot-pytest -q
  docker exec $liveTestPython python -m ruff check app tests
  docker exec $liveTestPython python -m mypy --no-incremental --config-file pyproject.toml app
  docker exec $liveTestPython python -m pip check
  docker exec $liveTestPython python tests/live/phase_1_to_4.py check

  $previousLiveFlag = $env:CHATBOT_LIVE_TESTS
  $previousEndpoint = $env:CHATBOT_LIVE_ENDPOINT
  Push-Location sdk
  try {
    npm.cmd ci
    npm.cmd run typecheck
    npm.cmd test
    npm.cmd run build
    npm.cmd run test:package
    node.exe node_modules/esbuild/bin/esbuild tests/live/phase_4.mjs --bundle --platform=node --format=esm --outfile=node_modules/.cache/phase4-live.mjs
    $env:CHATBOT_LIVE_TESTS = '1'
    $env:CHATBOT_LIVE_ENDPOINT = "http://127.0.0.1:$liveTestPort"
    node.exe node_modules/.cache/phase4-live.mjs
  } finally {
    $env:CHATBOT_LIVE_TESTS = $previousLiveFlag
    $env:CHATBOT_LIVE_ENDPOINT = $previousEndpoint
    Pop-Location
  }
}
```

Run the backend acceptance runner once on the fresh fixture database, then the
SDK runner. The December 9 run passed ten backend groups and six SDK
groups. They cover migrations/bootstrap, authorization/isolation, KB management
and retrieval, chat/history persistence, error sanitization, message/body limits,
refresh/resumption/revocation/cleanup, atomic rate limits, and SDK state/events.

## Phase 5 browser acceptance

Use the setup block with a fresh database. Playwright starts the host fixture
on port 3000 and uses `$liveTestPort` for the API. The test mounts the widget,
sends messages, checks draft preservation after a provider failure, ends the
anonymous session, and restores the authenticated transcript in a new widget.

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $PSNativeCommandUseErrorActionPreference = $true
  $previousLiveFlag = $env:CHATBOT_LIVE_TESTS
  $previousPort = $env:CHATBOT_LIVE_PORT
  $previousChannel = $env:PLAYWRIGHT_CHANNEL
  Push-Location sdk
  try {
    npm.cmd ci
    $env:CHATBOT_LIVE_TESTS = '1'
    $env:CHATBOT_LIVE_PORT = [string]$liveTestPort
    $env:PLAYWRIGHT_CHANNEL = 'chrome'
    node.exe node_modules/@playwright/test/cli.js test --config playwright.live.config.mjs
  } finally {
    $env:CHATBOT_LIVE_TESTS = $previousLiveFlag
    $env:CHATBOT_LIVE_PORT = $previousPort
    $env:PLAYWRIGHT_CHANNEL = $previousChannel
    Pop-Location
  }
}
```

Verify persistence in PostgreSQL before running the cleanup commands below.
The expected result `0|1|2|1` represents zero anonymous conversations, one
saved authenticated conversation, two messages, and one chat request.

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $PSNativeCommandUseErrorActionPreference = $true
  $counts = docker compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U postgres -d $liveTestDatabase -Atc "SELECT (SELECT count(*) FROM conversations WHERE external_session_id IS NOT NULL), (SELECT count(*) FROM conversations WHERE external_user_id = 'phase-5-visitor'), (SELECT count(*) FROM messages), (SELECT count(*) FROM chat_requests);"
  if ($counts -ne '0|1|2|1') { throw "Unexpected PostgreSQL counts: $counts" }
  $counts
}
```

## Phase 6 demo acceptance

Use the setup block with fresh disposable services. Leave localhost port 5173
free for the demo preview host. If using the Docker demo, stop just that
service with `docker compose --profile demo stop demo` before this check.
The flow uses the public SDK build, a real host token exchange, the running
API and deterministic provider doubles.
It exercises recovery from an initial connection error, sending a message,
mobile layout, End chat and rejection of the revoked session.

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $PSNativeCommandUseErrorActionPreference = $true
  $previousLiveFlag = $env:CHATBOT_LIVE_TESTS
  $previousPort = $env:CHATBOT_LIVE_PORT
  $previousChannel = $env:PLAYWRIGHT_CHANNEL
  Push-Location sdk
  try {
    npm.cmd ci
    npm.cmd run build
    npm.cmd run test:package
    Set-Location ../demo
    npm.cmd ci
    npm.cmd test
    npm.cmd run build
    Set-Location ../sdk
    $env:CHATBOT_LIVE_TESTS = '1'
    $env:CHATBOT_LIVE_PORT = [string]$liveTestPort
    $env:PLAYWRIGHT_CHANNEL = 'chrome'
    node.exe node_modules/@playwright/test/cli.js test --config playwright.demo.config.mjs
    $counts = docker compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U postgres -d $liveTestDatabase -Atc "SELECT (SELECT count(*) FROM conversations), (SELECT count(*) FROM messages), (SELECT count(*) FROM chat_requests)"
    if ($counts -ne '0|0|0') { throw "Unexpected rows after End chat ($counts)" }
  } finally {
    $env:CHATBOT_LIVE_TESTS = $previousLiveFlag
    $env:CHATBOT_LIVE_PORT = $previousPort
    $env:PLAYWRIGHT_CHANNEL = $previousChannel
    Pop-Location
  }
}
```

## Clean up the disposable stack

After capturing results, run this block in the same terminal. It handles a
partly created stack. The Compose PostgreSQL and Redis services and the
existing application database stay intact.

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $PSNativeCommandUseErrorActionPreference = $true
  if ($liveTestId -notmatch '^[a-f0-9]{32}$' -or $liveTestDatabase -ne "chatbot_live_test_$liveTestId") {
    throw 'The disposable test database name is missing or invalid.'
  }
  $currentContainers = docker ps -a --format '{{.Names}}'
  if ("sdk-live-test-python-$liveTestId" -in $currentContainers) {
    docker rm --force "sdk-live-test-python-$liveTestId"
  }
  if ("sdk-live-test-redis-$liveTestId" -in $currentContainers) {
    docker stop "sdk-live-test-redis-$liveTestId"
  }
  docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres -d postgres -c "DROP DATABASE IF EXISTS $liveTestDatabase;"
  docker compose ps
}
```

If setup failed before PostgreSQL started, no test database was created. The
existing PostgreSQL volume may report a collation-version mismatch after an
image or library change. Record it separately from acceptance results.
