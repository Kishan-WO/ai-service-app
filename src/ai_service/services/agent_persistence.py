"""Keep waiting agent runs in PostgreSQL, so they survive a restart (Day 19, task 7).

Two things have to be saved:
    the state of the agent       by LangGraph, in its checkpoint tables
    whose run it is, and what    in my `agent_runs` table
    it is waiting for

A row exists only while a run waits. It is removed as soon as somebody answers, BEFORE the
action runs: if the process dies in the middle, the run is gone and cannot be approved a
second time. An action that is not done is better than one that is done twice.
"""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.db.models import AgentRun
from ai_service.services import agent_runs
from ai_service.services.agent_graph import (
    STATE_TYPES,
    PendingCall,
    RunOutcome,
    use_checkpointer,
)
from ai_service.services.agent_runs import RUNS, RunStore

logger = logging.getLogger("ai_service.agent")

Sessions = async_sessionmaker[AsyncSession]


class ThreadedPostgresSaver(PostgresSaver):
    """LangGraph's Postgres saver, usable from async code by running it in a thread.

    The library's own async saver needs a kind of event loop that Windows does not use by
    default. This one works the same on Windows and in the Linux container.
    """

    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        return await asyncio.to_thread(self.get_tuple, config)

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        found = await asyncio.to_thread(
            lambda: list(self.list(config, filter=filter, before=before, limit=limit))
        )
        for item in found:
            yield item

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        return await asyncio.to_thread(self.put, config, checkpoint, metadata, new_versions)

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        await asyncio.to_thread(self.put_writes, config, writes, task_id, task_path)

    async def adelete_thread(self, thread_id: str) -> None:
        await asyncio.to_thread(self.delete_thread, thread_id)


def open_checkpointer(database_url: str) -> tuple[ConnectionPool[Any], ThreadedPostgresSaver]:
    """A pool and a saver for this database. Creates LangGraph's tables if they are missing."""
    address = make_url(database_url).set(drivername="postgresql")
    pool: ConnectionPool[Any] = ConnectionPool(
        address.render_as_string(hide_password=False),
        min_size=1,
        max_size=4,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=False,
    )
    try:
        pool.open(wait=True, timeout=10)
        saver = ThreadedPostgresSaver(
            pool, serde=JsonPlusSerializer(allowed_msgpack_modules=STATE_TYPES)
        )
        saver.setup()
    except BaseException:
        pool.close()
        raise
    return pool, saver


async def sync_run(sessions: Sessions, run_id: uuid.UUID, store: RunStore = RUNS) -> None:
    """Make the table agree with the store: a row if the run waits, no row otherwise.

    It never raises. If the database cannot be written, the run still works until a restart.
    """
    record = store.find(run_id)
    try:
        async with sessions() as session:
            if record is None or record.status != "waiting_for_approval":
                await session.execute(delete(AgentRun).where(AgentRun.run_id == run_id))
            else:
                outcome = record.outcome
                await session.merge(
                    AgentRun(
                        run_id=run_id,
                        tenant_id=record.tenant_id,
                        user_id=record.user_id,
                        waiting_for={
                            "calls": [
                                {"id": p.id, "tool": p.tool, "arguments": p.arguments}
                                for p in outcome.pending
                            ],
                            "seconds_left": outcome.seconds_left,
                        },
                        updated_at=datetime.now(UTC),
                    )
                )
            await session.commit()
    except Exception as exc:
        logger.warning("agent run could not be saved (%s)", type(exc).__name__)


async def restore_runs(sessions: Sessions, store: RunStore = RUNS) -> int:
    """After a start: put the waiting runs back into the store, and drop the expired ones."""
    restored = 0
    async with sessions() as session:
        for row in list(await session.scalars(select(AgentRun))):
            # SQLite (the tests) gives back a time without a zone; it was saved as UTC
            saved_at = row.updated_at
            if saved_at.tzinfo is None:
                saved_at = saved_at.replace(tzinfo=UTC)
            age = (datetime.now(UTC) - saved_at).total_seconds()
            if age >= agent_runs.WAITING_TTL_SECONDS:
                await session.delete(row)
                continue
            calls = tuple(
                PendingCall(c["id"], c["tool"], c["arguments"]) for c in row.waiting_for["calls"]
            )
            outcome = RunOutcome(
                "waiting_for_approval",
                pending=calls,
                seconds_left=row.waiting_for["seconds_left"],
            )
            store.restore(row.run_id, row.tenant_id, row.user_id, outcome, age)
            restored += 1
        await session.commit()
    return restored


async def keep_runs_in_database(
    database_url: str, sessions: Sessions
) -> ConnectionPool[Any] | None:
    """Called when the API starts. Returns the pool to close at the end.

    Without a working database the agent keeps its state in memory, as before.
    """
    if not database_url.startswith("postgresql"):
        return None
    try:
        pool, saver = await asyncio.to_thread(open_checkpointer, database_url)
        use_checkpointer(saver)
        restored = await restore_runs(sessions)
    except Exception as exc:
        logger.warning(
            "agent runs are kept in memory only, they will not survive a restart (%s)",
            type(exc).__name__,
        )
        return None
    logger.info("agent runs are saved in the database; %d waiting runs restored", restored)
    return pool
