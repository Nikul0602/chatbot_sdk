# Security Policy

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report vulnerabilities privately using GitHub Private Vulnerability Reporting for this repository:
https://github.com/Nikul0602/chatbot_sdk/security/advisories/new

If private reporting is not enabled yet, open a minimal issue asking the maintainer for a private contact channel without disclosing exploit details, tokens, or reproduction payloads.

Please include:
- A clear description of the issue and affected component (`backend/`, `sdk/`, or `demo/`).
- Steps or a minimal proof of concept to reproduce the behavior.
- Potential impact and any suggested remediation.

## Supported Versions

This repository is currently maintained on the latest commit of the default branch (no hosted service or published npm package is maintained).

## Security Boundaries for Self-Hosters

This platform is designed around strict separation between server-side secrets and browser code:

- **Never commit `.env` or secret files.** Use `.env.example` as a template and rotate `JWT_SECRET`, `SESSION_TOKEN_SECRET`, `INSTALLATION_API_KEY`, and AI-provider keys if accidentally exposed.
- **Keep AI-provider and installation keys server-side only.** `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, `EMBEDDING_API_KEY`, `JWT_SECRET`, `SESSION_TOKEN_SECRET`, and `INSTALLATION_API_KEY` (and `INSTALLATION_API_KEY_PREVIOUS`) belong only in backend environment variables or secret stores—never in `VITE_*` variables, browser bundles, or SDK options.
- **Use explicit `ALLOWED_ORIGINS`.** Wildcard (`*`) and malformed origins are rejected by backend configuration validation.
- **Disable `DEMO_REPLIES` before real usage.** `DEMO_REPLIES=true` skips retrieval and model calls for `DEMO_BOT_ID`; its default is `false`.
- **Single-operator MVP model.** Each installation supports one operator account; operator login and knowledge-base routes require operator authentication, and SDK tokens remain short-lived and scoped.
- **Real AI-provider testing.** Automated and local live acceptance checks use deterministic provider test doubles or `DEMO_REPLIES=true`; run your own bounded smoke check with real credentials before exposing an installation to production traffic.
