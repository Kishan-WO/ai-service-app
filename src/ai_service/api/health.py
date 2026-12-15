"""GET /health: can the app do its work right now? (Day 21, after the failure drill)

    200 {"status": "ok"}                            everything it needs answers
    200 {"status": "degraded", "down": ["redis"]}   chat and search work, uploads do not
    503 {"status": "unavailable", "down": [...]}    no database: nothing useful works

503 is what makes Docker, or a load balancer, stop sending users here. Redis alone does not,
because most of the app works without it.
"""

import asyncio
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from ai_service.api.deps import SessionFactory

logger = logging.getLogger("ai_service.health")

CHECK_SECONDS = 3.0  # a check that hangs is a failed check

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request, session_factory: SessionFactory) -> JSONResponse:
    down: list[str] = []
    try:
        async with asyncio.timeout(CHECK_SECONDS):
            async with session_factory() as session:
                await session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("health: the database does not answer (%s)", type(exc).__name__)
        down.append("database")

    # made when the app starts; the tests that skip the start have none
    queue = getattr(request.app.state, "job_queue", None)
    if queue is not None:
        try:
            async with asyncio.timeout(CHECK_SECONDS):
                await queue.ping()
        except Exception as exc:
            logger.warning("health: redis does not answer (%s)", type(exc).__name__)
            down.append("redis")

    if not down:
        return JSONResponse({"status": "ok"})
    broken = "database" in down
    return JSONResponse(
        {"status": "unavailable" if broken else "degraded", "down": down},
        status_code=503 if broken else 200,
    )
