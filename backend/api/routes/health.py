"""Health check. Error details go to the log, not to anonymous callers."""

import asyncio
import logging

import redis.asyncio as aioredis
from fastapi import APIRouter, Response
from sqlalchemy import text

from backend.core.config import settings
from backend.core.database import engine
from backend.core.storage import get_storage_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


async def _database() -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1 FROM users LIMIT 1"))


async def _redis() -> None:
    async with aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=3) as client:
        await client.ping()


async def _storage() -> None:
    await asyncio.to_thread(lambda: get_storage_client().ping())


@router.get("")
async def health_check(response: Response) -> dict:
    """Check every required dependency. Responds 503 if one is down."""
    checks = {"database": _database, "storage": _storage}
    if not settings.CELERY_TASK_ALWAYS_EAGER:
        checks["redis"] = _redis
    result = {}
    for name, check in checks.items():
        try:
            await asyncio.wait_for(check(), timeout=5)
            result[name] = "healthy"
        except Exception as e:
            logger.warning("Health check failed for %s: %s", name, e)
            result[name] = "unhealthy"
    healthy = all(value == "healthy" for value in result.values())
    if not healthy:
        response.status_code = 503
    return {
        "status": "healthy" if healthy else "unhealthy",
        "demo_mode": settings.DEMO_MODE,
        "dependencies": result,
    }
