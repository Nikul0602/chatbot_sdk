"""FastAPI application construction and runtime wiring."""

from __future__ import annotations

import asyncio
import sys
from functools import partial

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp

from app.api.router import router as api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_runtime_logging
from app.core.middleware import RequestBodySizeLimitMiddleware, RequestIDMiddleware
from app.integrations.embedding_provider import close_shared_embedding_providers
from app.integrations.redis_client import close_redis_client
from app.services.auth_service import AnonymousSessionCleanupRunner
from app.services.startup_service import startup_service


class _ChatbotAPI(FastAPI):
    def __init__(self, allowed_origins: list[str]) -> None:
        super().__init__(title="Chatbot API")
        self._allowed_origins = allowed_origins

    def build_middleware_stack(self) -> ASGIApp:
        # Wrap FastAPI's outer error handler as well as normal route responses.
        return RequestIDMiddleware(
            CORSMiddleware(
                super().build_middleware_stack(),
                allow_origins=self._allowed_origins,
                allow_credentials=True,
                allow_methods=["*"],
                allow_headers=["*"],
                expose_headers=["X-Request-ID", "Retry-After"],
            )
        )


def create_event_loop() -> asyncio.AbstractEventLoop:
    """Return an asyncio event loop compatible with Psycopg async mode."""

    if sys.platform == "win32":
        return asyncio.SelectorEventLoop()
    return asyncio.new_event_loop()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the configured API application."""

    configure_runtime_logging()
    configured_settings = settings or get_settings()
    cleanup_runner = AnonymousSessionCleanupRunner()
    application = _ChatbotAPI(configured_settings.allowed_origins)
    application.add_middleware(RequestBodySizeLimitMiddleware)
    application.include_router(api_router)
    application.router.add_event_handler("startup", configure_runtime_logging)
    application.router.add_event_handler("startup", partial(startup_service, configured_settings))
    application.router.add_event_handler("startup", cleanup_runner.start)
    application.router.add_event_handler("shutdown", cleanup_runner.stop)
    application.router.add_event_handler("shutdown", close_shared_embedding_providers)
    application.router.add_event_handler("shutdown", close_redis_client)
    register_exception_handlers(application)
    return application


app = create_app()


if __name__ == "__main__":
    from app.__main__ import run_server

    raise SystemExit(run_server())
