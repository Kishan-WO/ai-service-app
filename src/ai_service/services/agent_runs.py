"""The runs of the agent that wait for a person (Day 18, task 5, step 3).

A run that is waiting for a yes or a no must be found again by its id, and only by the user who
started it. This store keeps them in memory, refuses a second answer to the same question, and
lets a wait that nobody answers run out. `agent_persistence.py` copies the waiting runs to the
database and puts them back after a restart (Day 19, task 7).

"One answer only" does not need a lock: `claim` checks the status and changes it with no `await`
in between, and the event loop runs one piece of code at a time.
"""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from ai_service.core.exceptions import AgentRunNotFoundError, AgentRunNotWaitingError
from ai_service.services.agent_graph import RunOutcome, forget_run

WAITING_TTL_SECONDS = 15 * 60  # an unanswered question is dropped after this long
MAX_WAITING_PER_USER = 5

Status = Literal["waiting_for_approval", "deciding", "done"]


@dataclass
class RunRecord:
    run_id: uuid.UUID
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    status: Status
    outcome: RunOutcome
    touched: float  # clock time of the last change: a wait runs out from here


class RunStore:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._runs: dict[uuid.UUID, RunRecord] = {}
        self._clock = clock

    def add(
        self, run_id: uuid.UUID, tenant_id: uuid.UUID, user_id: uuid.UUID, outcome: RunOutcome
    ) -> RunRecord:
        record = RunRecord(run_id, tenant_id, user_id, "deciding", outcome, self._clock())
        self.settle(record, outcome)
        self._runs[run_id] = record
        return record

    def settle(self, record: RunRecord, outcome: RunOutcome) -> None:
        """The run stopped again: it waits for a person once more, or it is over."""
        record.outcome = outcome
        record.status = (
            "waiting_for_approval" if outcome.status == "waiting_for_approval" else "done"
        )
        record.touched = self._clock()
        if record.status == "done":
            forget_run(str(record.run_id))  # the saved state is not needed any more

    def restore(
        self,
        run_id: uuid.UUID,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        outcome: RunOutcome,
        age: float,
    ) -> None:
        """Put back a run that was waiting before a restart. It keeps its age, so a restart
        does not give it more time."""
        self.add(run_id, tenant_id, user_id, outcome).touched = self._clock() - age

    def find(self, run_id: uuid.UUID) -> RunRecord | None:
        """For the code that saves runs. A request must use `get`, which checks the owner."""
        return self._runs.get(run_id)

    def get(self, run_id: uuid.UUID, user_id: uuid.UUID) -> RunRecord:
        """Another user's run is reported exactly like a missing one."""
        record = self._runs.get(run_id)
        if record is None or record.user_id != user_id:
            raise AgentRunNotFoundError()
        return record

    def claim(self, run_id: uuid.UUID, user_id: uuid.UUID) -> RunRecord:
        """Take the right to answer. It works once: a second answer finds nothing to answer."""
        record = self.get(run_id, user_id)
        if record.status != "waiting_for_approval":
            raise AgentRunNotWaitingError()
        record.status = "deciding"
        return record

    def discard(self, run_id: uuid.UUID) -> None:
        self._runs.pop(run_id, None)
        forget_run(str(run_id))

    def waiting_count(self, user_id: uuid.UUID) -> int:
        return sum(
            1
            for r in self._runs.values()
            if r.user_id == user_id and r.status in ("waiting_for_approval", "deciding")
        )

    def purge(self, ttl: float | None = None) -> int:
        """Drop the runs nobody touched for `ttl` seconds. A run being decided is kept."""
        limit = WAITING_TTL_SECONDS if ttl is None else ttl
        now = self._clock()
        old = [
            r.run_id
            for r in self._runs.values()
            if r.status != "deciding" and now - r.touched >= limit
        ]
        for run_id in old:
            self.discard(run_id)
        return len(old)

    def clear(self) -> None:
        for run_id in list(self._runs):
            self.discard(run_id)


RUNS = RunStore()
