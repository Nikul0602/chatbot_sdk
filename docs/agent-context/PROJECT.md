# Project Context

## Product

This repository builds a self-hosted chatbot platform. A deployer clones or
installs the project, runs the backend, configures its own AI-provider
credentials, and embeds the TypeScript SDK in its application.

For the MVP, each self-hosted backend has one operator who configures and owns
the bot or bots. Visitors to that operator's host applications use the chatbot
as end users; they are not platform bot owners. One installation does not host
multiple independent owners in the MVP.

Each bot has its own knowledge base. The operator manages documents through
protected HTTP routes or the local CLI. PostgreSQL stores chunks and indexes
their embeddings with `pgvector`. Embedding options include OpenAI, Gemini,
local Qwen3 and an OpenAI-compatible server.

The SDK provides a headless client and an embeddable browser widget. The local
demo shows how to mount it and issue anonymous sessions. Operators manage
the installation through backend configuration, the API and the CLI.

## Architecture

```text
Host website/application
        |
TypeScript SDK and optional widget
        |
FastAPI backend
   |        |        |
PostgreSQL Redis  Provider adapter
```

- PostgreSQL is the durable source of truth (including `pgvector` storage for
  bot-scoped knowledge documents and chunk embeddings).
- Redis is for rate limiting and temporary state.
- Each bot has an isolated knowledge base stored in PostgreSQL `pgvector`
  (`knowledge_documents` and `knowledge_chunks`, strictly filtered by `bot_id`).
- The backend owns authentication, authorization, validation, persistence, and
  AI-provider calls.
- The browser SDK owns UI state, API transport, and conversation presentation.

## Repository layout

- `backend/`: Python backend package, API schemas, and unit/integration tests
- `sdk/`: TypeScript SDK package and public types
- `demo/`: local SDK demonstration application
- `docs/agent-context/`: durable context for coding agents
- `docs/guides/`: user-facing explanations of implementation concepts
- `.agents/skills/`: repository-local Codex skills
- `.github/`: CI and GitHub Copilot instructions

## Local development

[Docker Compose](../../docker-compose.yml) starts PostgreSQL and Redis by
default. Target `api` to add migrations and FastAPI or `demo` for the complete
loopback stack. The [local commands](../guides/local-development-commands.md)
also cover host development. The demo's server exchanges the installation
key for an anonymous SDK token. Only the public API origin, bot ID and
short-lived token reach browser code.

## Implementation authority

The [master plan](../../MASTER_IMPLEMENTATION_PLAN.md) defines scope and
phase order. See [STATUS.md](STATUS.md) for verification and remaining work
and the [implementation audit](../reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md)
for individual findings. Earlier planning documents are historical inputs.
