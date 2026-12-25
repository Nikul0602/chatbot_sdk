# Contributing

Thank you for contributing to the Chatbot Platform.

## Local Setup

See the [README quick start](README.md#quick-start) and [local PowerShell guide](docs/guides/local-development-commands.md) for running the backend, SDK, and local Docker demo.

- Copy `.env.example` to `.env` for local runs. Never commit `.env` or any real API keys, tokens, or secrets.
- Keep AI-provider keys and `INSTALLATION_API_KEY` strictly server-side—never place them in `sdk/`, `demo/src/`, or `VITE_*` variables.
- Automated tests must not call live paid AI providers; mock provider boundaries with fake credentials.

## Checks Before Opening a Pull Request

GitHub Actions (`.github/workflows/ci.yml`) runs these checks on pushes and pull requests:

### Backend (`backend/`)
```sh
python -m pip install -c constraints.txt -e ".[dev]"
python -m ruff check app tests
python -m mypy app
python -m pytest -q
```

### SDK (`sdk/`)
```sh
npm ci
npm run typecheck
npm test
npm run build
npm run test:package
# Install Chromium once or set PLAYWRIGHT_CHANNEL=chrome
npm run test:widget
```

### Demo (`demo/`, after building `sdk/`)
```sh
npm ci
npm test
npm run build
```

## Making Changes

- Follow the repository conventions in [AGENTS.md](AGENTS.md) and [docs/agent-context/README.md](docs/agent-context/README.md).
- Keep pull requests focused and include automated tests for behavioral changes.
- Do not include machine-specific absolute links (`file:///...`) in documentation; use repository-relative links.
- For security vulnerabilities, see [SECURITY.md](SECURITY.md) instead of opening a public issue.
