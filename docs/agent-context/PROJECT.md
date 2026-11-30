# Project Context

## Product

This repository builds a self-hosted chatbot platform. A deployer clones or
installs the project, runs the backend, configures its own AI-provider
credentials, and embeds the TypeScript SDK in its application.

For the MVP, each self-hosted backend has one operator who configures and owns
the bot or bots. Visitors to that operator's host applications use the chatbot
as end users; they are not platform bot owners. One installation does not host
multiple independent owners in the MVP.

The MVP includes an operator-managed, bot-scoped knowledge base. Chat replies
must retrieve relevant content only from the selected bot's knowledge base.
The operator manages documents via protected operator JWT endpoints or the
local backend CLI, backed by PostgreSQL `pgvector` and OpenAI, Gemini, or
open-source `Qwen/Qwen3-Embedding-0.6B` embeddings (decided 2026-11-29;
implementation pending Phase 3 approval).

There is no separate customer dashboard or administration frontend planned for
the MVP. The SDK can still include an embeddable browser widget; “no frontend”
does not mean that browser code may hold backend or provider secrets.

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

## Implementation authority

`MASTER_IMPLEMENTATION_PLAN.md` defines phase order and scope. Earlier planning
documents are reference material only. The technical issue report records known
debt that will be addressed after the planned master implementation unless the
user changes that priority.
