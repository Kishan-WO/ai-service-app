"""The store of waiting runs (Day 18, task 5, step 3): who may answer, how often, how long."""

import uuid

import pytest

from ai_service.core.exceptions import AgentRunNotFoundError, AgentRunNotWaitingError
from ai_service.services.agent import AgentResult
from ai_service.services.agent_graph import PendingCall, RunOutcome
from ai_service.services.agent_runs import RunStore

MINE, OTHER = uuid.uuid4(), uuid.uuid4()
TENANT = uuid.uuid4()


def waiting() -> RunOutcome:
    call = PendingCall("t1", "create_ticket", {"title": "x"})
    return RunOutcome("waiting_for_approval", pending=(call,), seconds_left=30.0)


def done() -> RunOutcome:
    result = AgentResult("Done.", "answered", (), 0, 1, None, None)
    return RunOutcome("done", result=result)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def new_store() -> tuple[RunStore, Clock]:
    clock = Clock()
    return RunStore(clock), clock


def test_only_the_owner_finds_a_run() -> None:
    store, _ = new_store()
    run_id = uuid.uuid4()
    store.add(run_id, TENANT, MINE, waiting())

    assert store.get(run_id, MINE).status == "waiting_for_approval"
    with pytest.raises(AgentRunNotFoundError):
        store.get(run_id, OTHER)  # reported like a run that does not exist
    with pytest.raises(AgentRunNotFoundError):
        store.get(uuid.uuid4(), MINE)


def test_a_run_can_be_claimed_once() -> None:
    store, _ = new_store()
    run_id = uuid.uuid4()
    store.add(run_id, TENANT, MINE, waiting())

    assert store.claim(run_id, MINE).status == "deciding"

    with pytest.raises(AgentRunNotWaitingError):
        store.claim(run_id, MINE)  # the second answer finds nothing to answer
    with pytest.raises(AgentRunNotFoundError):
        store.claim(run_id, OTHER)


def test_a_run_that_is_over_cannot_be_claimed() -> None:
    store, _ = new_store()
    run_id = uuid.uuid4()
    store.add(run_id, TENANT, MINE, done())

    assert store.get(run_id, MINE).status == "done"
    with pytest.raises(AgentRunNotWaitingError):
        store.claim(run_id, MINE)


def test_a_run_can_wait_again_after_an_answer() -> None:
    store, _ = new_store()
    run_id = uuid.uuid4()
    record = store.add(run_id, TENANT, MINE, waiting())
    store.claim(run_id, MINE)

    store.settle(record, waiting())  # the agent asked for another risky action

    assert store.claim(run_id, MINE).status == "deciding"
    store.settle(record, done())
    assert record.status == "done"


def test_a_wait_that_nobody_answers_runs_out() -> None:
    store, clock = new_store()
    old, young, deciding, finished = (uuid.uuid4() for _ in range(4))
    store.add(old, TENANT, MINE, waiting())
    store.add(deciding, TENANT, MINE, waiting())
    store.claim(deciding, MINE)
    store.add(finished, TENANT, MINE, done())
    clock.now += 600
    store.add(young, TENANT, MINE, waiting())
    clock.now += 400

    dropped = store.purge(ttl=900)

    assert dropped == 2  # the old waiting run and the finished one
    for gone in (old, finished):
        with pytest.raises(AgentRunNotFoundError):
            store.get(gone, MINE)
    assert store.get(young, MINE).status == "waiting_for_approval"
    assert store.get(deciding, MINE).status == "deciding"  # being answered: kept


def test_the_waiting_runs_of_a_user_are_counted() -> None:
    store, _ = new_store()
    first, second = uuid.uuid4(), uuid.uuid4()
    store.add(first, TENANT, MINE, waiting())
    store.add(second, TENANT, MINE, waiting())
    store.claim(second, MINE)
    store.add(uuid.uuid4(), TENANT, MINE, done())
    store.add(uuid.uuid4(), TENANT, OTHER, waiting())

    assert store.waiting_count(MINE) == 2  # waiting and being answered; not the finished one
    assert store.waiting_count(OTHER) == 1


def test_clear_forgets_everything() -> None:
    store, _ = new_store()
    run_id = uuid.uuid4()
    store.add(run_id, TENANT, MINE, waiting())

    store.clear()

    with pytest.raises(AgentRunNotFoundError):
        store.get(run_id, MINE)
