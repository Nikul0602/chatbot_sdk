"""Health endpoint for the API and its required backing services."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Literal
from weakref import WeakKeyDictionary

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from app.database.session import get_engine
from app.integrations.redis_client import create_redis_client

logger = logging.getLogger(__name__)
router = APIRouter()
HEALTH_CHECK_TIMEOUT_SECONDS = 5.0
_inflight_probes: WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Task[bool]]] = (
    WeakKeyDictionary()
)


class HealthResponse(BaseModel):
    """Successful liveness or readiness response."""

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


def _finish_probe(
    done: asyncio.Task[bool],
    loop_inflight: dict[str, asyncio.Task[bool]],
    name: str,
) -> None:
    if loop_inflight.get(name) is done:
        loop_inflight.pop(name, None)
    if not done.cancelled():
        done.exception()


@router.get("/live", response_model=HealthResponse)
async def liveness_check() -> HealthResponse:
    """Process-only liveness probe; does not query backing services."""
    return HealthResponse(status="ok")


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Readiness probe returning 200 only when PostgreSQL and Redis respond within deadline."""
    loop = asyncio.get_running_loop()
    loop_inflight = _inflight_probes.setdefault(loop, {})
    # Avoid piling up connections when a cancelled driver probe (e.g. psycopg) is still unwinding.
    if any(not task.done() for task in loop_inflight.values()):
        raise HTTPException(status_code=503, detail="A required service is unavailable.")

    tasks: dict[str, asyncio.Task[bool]] = {}
    for name, check in (("postgresql", _check_database), ("redis", _check_redis)):
        task = asyncio.create_task(_check_service(name, check))
        loop_inflight[name] = task
        task.add_done_callback(partial(_finish_probe, loop_inflight=loop_inflight, name=name))
        tasks[name] = task

    done, pending = await asyncio.wait(tasks.values(), timeout=HEALTH_CHECK_TIMEOUT_SECONDS)
    if pending:
        for task in pending:
            task.cancel()
        # Yield once so cooperative probes unwind without blocking on stalled TCP teardown.
        await asyncio.sleep(0)
        logger.warning("Health readiness check timed out")
        raise HTTPException(status_code=503, detail="A required service is unavailable.")
    if not all(task.result() for task in done):
        raise HTTPException(status_code=503, detail="A required service is unavailable.")
    return HealthResponse(status="ok")
