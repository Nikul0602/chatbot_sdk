"""Health endpoint for the API and its required backing services."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from app.database.session import get_engine
from app.integrations.redis_client import create_redis_client

logger = logging.getLogger(__name__)
router = APIRouter()


class HealthResponse(BaseModel):
    """Successful health-check response."""

    status: Literal["ok"]


async def _check_database() -> None:
    """Verify that PostgreSQL accepts a lightweight query."""
    async with get_engine().connect() as connection:
        await connection.execute(text("SELECT 1"))


async def _check_redis() -> None:
    """Verify Redis connectivity using the shared client configuration and close the probe."""
    client = create_redis_client()
    try:
        await client.ping()
    finally:
        await client.aclose()


async def _check_service(name: str, check: Callable[[], Awaitable[None]]) -> bool:
    """Run a service check and log failures without exposing connection details."""
    try:
        await check()
    except Exception:
        logger.warning("Health check failed for %s", name)
        return False
    return True


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return healthy only when both PostgreSQL and Redis respond."""
    database_ok, redis_ok = await asyncio.gather(
        _check_service("postgresql", _check_database),
        _check_service("redis", _check_redis),
    )
    if not database_ok or not redis_ok:
        raise HTTPException(status_code=503, detail="A required service is unavailable.")
    return HealthResponse(status="ok")
