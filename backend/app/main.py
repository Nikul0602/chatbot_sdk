"""FastAPI application construction and runtime wiring."""

from __future__ import annotations

import asyncio
import sys
from functools import partial

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.api.router import router as api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.middleware import ChatRequestBodySizeLimitMiddleware, RequestIDMiddleware
from app.integrations.redis_client import close_redis_client
from app.services.auth_service import AnonymousSessionCleanupRunner
from app.services.startup_service import startup_service


def create_event_loop() -> asyncio.AbstractEventLoop:
    """Return an asyncio event loop compatible with Psycopg async mode."""

    if sys.platform == "win32":
        return asyncio.SelectorEventLoop()
    return asyncio.new_event_loop()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the configured API application."""

    configured_settings = settings or get_settings()
    cleanup_runner = AnonymousSessionCleanupRunner()
    application = FastAPI(title="Chatbot API")
    # Keep CORS and request IDs outside the size limiter so rejected requests
    # receive the same browser headers and request ID as normal responses.
    application.add_middleware(ChatRequestBodySizeLimitMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=configured_settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(RequestIDMiddleware)
    application.include_router(api_router)
    application.router.add_event_handler("startup", partial(startup_service, configured_settings))
    application.router.add_event_handler("startup", cleanup_runner.start)
    application.router.add_event_handler("shutdown", cleanup_runner.stop)
    application.router.add_event_handler("shutdown", close_redis_client)
    register_exception_handlers(application)
    return application


app = create_app()


if __name__ == "__main__":
    from app.__main__ import run_server

    raise SystemExit(run_server())
