# Configure a Phase 2.11 installation

Phase 2.11 supports one operator per backend installation. The trusted host
application's backend uses an installation key to request short-lived SDK
tokens. Keep both the bootstrap password and installation key on the backend;
do not include them in browser code or SDK configuration.

## Configure the operator and default bot

Copy `.env.example` to `.env` if a root `.env` does not already exist. Set:

```dotenv
OPERATOR_EMAIL=you@example.com
OPERATOR_BOOTSTRAP_PASSWORD=<unique password for first startup>
INSTALLATION_API_KEY=<random installation secret, at least 32 characters>
DEFAULT_BOT_NAME=Support Bot
DEFAULT_BOT_MODEL=default
DEFAULT_BOT_SYSTEM_PROMPT=You are a helpful assistant.
```

Generate independent random secrets locally, for example:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Generate separate values for the bootstrap password, installation key,
`JWT_SECRET` and `SESSION_TOKEN_SECRET`. The password must have at least
eight characters and fit in 72 UTF-8 bytes. Each key or signing secret
must have at least 32 characters. Store these values in the deployment's
secret store or the ignored local `.env`. The [Compose API](local-development-commands.md) applies migrations before
startup. Apply them manually when running Python on the host. On
first startup, it creates the configured operator and assigns the default bot
to that account. After confirming startup, remove `OPERATOR_BOOTSTRAP_PASSWORD`
from the environment. The operator can sign in at `POST /api/v1/auth/login`
using `OPERATOR_EMAIL` and the bootstrap password.

There is no public `/api/v1/auth/register` endpoint. Only the configured
operator can sign in; other user records are disabled during startup.

Login is subject to [Redis limits](phase-2.12-rate-limiting.md) by IP,
normalized email and installation.

## Request an SDK session token

Call `POST /api/v1/auth/session_token` from the trusted host backend, using the
installation key as a bearer credential. For an anonymous visitor, send only
the bot ID. The [local demo handler](../../demo/server/session.mjs) does
this automatically. The manual example assumes the key is already in the
trusted process environment. PowerShell does not import `.env` on its own.

```powershell
if (-not $env:INSTALLATION_API_KEY) { throw 'Missing server installation key' }
$headers = @{ Authorization = "Bearer $env:INSTALLATION_API_KEY" }
$body = @{ bot_id = "00000000-0000-0000-0000-000000000002" } | ConvertTo-Json
$session = Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/api/v1/auth/session_token" `
  -Method Post `
  -Headers $headers `
  -ContentType "application/json" `
  -Body $body
```

The example uses the local startup bot. Use HTTPS for a remote backend and
keep `$session` out of logs. For a host-authenticated visitor, the trusted
backend may include `external_user_id` after verifying that identity. For
resumption, include the saved `conversation_id` and obtain a fresh token
bound to it. Send only the short-lived SDK token to the browser.

## Rotate the installation key

1. Generate a new random value of at least 32 characters.
2. Set `INSTALLATION_API_KEY` to the new value and
   `INSTALLATION_API_KEY_PREVIOUS` to the current value in the deployment
   secret store.
3. Restart the backend and update trusted host backends to use the new key.
   During this overlap, the backend accepts either configured key.
4. After all callers have moved, remove `INSTALLATION_API_KEY_PREVIOUS` and
   restart the backend. The old key is then rejected.

The platform compares keys in constant time. It does not return or log the
configured key in API responses.
