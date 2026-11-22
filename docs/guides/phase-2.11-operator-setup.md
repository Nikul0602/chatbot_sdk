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

Run that command once for the bootstrap password and once for the installation
key. Set the values in the deployment's secret store or the ignored local
`.env`. Start the backend after PostgreSQL migrations have been applied. On
first startup, it creates the configured operator and assigns the default bot
to that account. After confirming startup, remove `OPERATOR_BOOTSTRAP_PASSWORD`
from the environment. The operator can sign in at `POST /api/v1/auth/login`
using `OPERATOR_EMAIL` and the bootstrap password.

There is no public `/api/v1/auth/register` endpoint. Only the configured
operator can sign in; other user records are disabled during startup.

## Request an SDK session token

Call `POST /api/v1/auth/session_token` from the trusted host backend, using the
installation key as a bearer credential. For an anonymous visitor, send only
the bot ID:

```powershell
$headers = @{ Authorization = "Bearer $env:INSTALLATION_API_KEY" }
$body = @{ bot_id = "<configured bot UUID>" } | ConvertTo-Json
Invoke-RestMethod `
  -Uri "https://<your backend>/api/v1/auth/session_token" `
  -Method Post `
  -Headers $headers `
  -ContentType "application/json" `
  -Body $body
```

For a host-authenticated visitor, the trusted backend may also include
`external_user_id` after verifying that identity itself. The returned
short-lived SDK token is intended for the browser SDK; the installation key is
not.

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
