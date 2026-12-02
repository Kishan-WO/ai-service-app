"""core/tracing.py (Day 15): off by setting or missing key, and fail open. A fake client stands in
for the Langfuse SDK, so nothing is sent anywhere."""

from types import TracebackType
from typing import Any

import pytest
from pydantic import ValidationError

from ai_service.core import tracing
from ai_service.core.config import Settings
from ai_service.core.tracing import Tracer, build_client


def make_settings(**fields: Any) -> Settings:
    return Settings(
        _env_file=None, SECRET_KEY="x" * 40, DATABASE_URL="sqlite+aiosqlite://", **fields
    )


class FakeObservation:
    def __init__(self, record: dict[str, Any], fail_update: bool) -> None:
        self.record = record
        self.fail_update = fail_update

    def update(self, **fields: Any) -> None:
        if self.fail_update:
            raise RuntimeError("update broke")
        self.record.setdefault("updates", []).append(fields)


class FakeManager:
    def __init__(
        self, record: dict[str, Any], fail_update: bool, fail_exit: bool, open_spans: list[str]
    ) -> None:
        self.record = record
        self.fail_update = fail_update
        self.fail_exit = fail_exit
        self.open_spans = open_spans

    def __enter__(self) -> FakeObservation:
        self.open_spans.append(self.record["start"]["name"])
        return FakeObservation(self.record, self.fail_update)

    def __exit__(
        self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.record["exit"] = kind
        self.open_spans.pop()
        if self.fail_exit:
            raise RuntimeError("exit broke")


class FakeOpenObservation:
    """What `start_observation` gives: a span that is ended by hand."""

    def __init__(self, record: dict[str, Any], fail_update: bool, fail_end: bool) -> None:
        self.record = record
        self.fail_update = fail_update
        self.fail_end = fail_end

    def update(self, **fields: Any) -> None:
        if self.fail_update:
            raise RuntimeError("update broke")
        self.record.setdefault("updates", []).append(fields)

    def score(self, **fields: Any) -> None:
        if self.fail_update:
            raise RuntimeError("score broke")
        self.record.setdefault("scores", []).append(fields)

    def end(self) -> None:
        if self.fail_end:
            raise RuntimeError("end broke")
        self.record["ended"] = True


class FakeClient:
    def __init__(
        self, fail_start: bool = False, fail_update: bool = False, fail_exit: bool = False
    ) -> None:
        self.fail_start = fail_start
        self.fail_update = fail_update
        self.fail_exit = fail_exit
        self.spans: list[dict[str, Any]] = []
        self.open_spans: list[str] = []  # the names of the spans that are open now, outermost first
        self.shut_down = False
        self.current_updates: list[dict[str, Any]] = []
        self.fail_current = False

    def start_as_current_observation(self, **fields: Any) -> FakeManager:
        if self.fail_start:
            raise RuntimeError("start broke")
        record: dict[str, Any] = {
            "start": fields,
            "parent": self.open_spans[-1] if self.open_spans else None,
        }
        self.spans.append(record)
        return FakeManager(record, self.fail_update, self.fail_exit, self.open_spans)

    def start_observation(self, **fields: Any) -> FakeOpenObservation:
        if self.fail_start:
            raise RuntimeError("start broke")
        record: dict[str, Any] = {
            "start": fields,
            "parent": self.open_spans[-1] if self.open_spans else None,
        }
        self.spans.append(record)
        return FakeOpenObservation(record, self.fail_update, self.fail_exit)

    def update_current_span(self, **fields: Any) -> None:
        if self.fail_current:
            raise RuntimeError("no")
        self.current_updates.append(fields)

    def shutdown(self) -> None:
        self.shut_down = True


@pytest.fixture(autouse=True)
def clean_warnings() -> None:
    tracing._warned.clear()


def test_a_span_is_started_and_updated_with_what_the_stage_gives() -> None:
    client = FakeClient()
    with Tracer(client).span("retrieval", as_type="retriever", input={"q": "hi"}) as span:
        span.update(output={"n": 2})
    start = client.spans[0]["start"]
    assert (start["name"], start["as_type"], start["input"]) == (
        "retrieval",
        "retriever",
        {"q": "hi"},
    )
    assert client.spans[0]["updates"] == [{"output": {"n": 2}}]
    assert client.spans[0]["exit"] is None


def test_an_error_in_the_block_goes_on_and_marks_the_span_with_the_type_name_only() -> None:
    client = FakeClient()
    with pytest.raises(KeyError):
        with Tracer(client).span("stage"):
            raise KeyError("text from the user that must not be sent")
    sent = str(client.spans[0]["updates"])
    assert "ERROR" in sent and "KeyError" in sent and "must not be sent" not in sent
    assert client.spans[0]["exit"] is KeyError


@pytest.mark.parametrize(
    "client",
    [
        FakeClient(fail_start=True),
        FakeClient(fail_update=True),
        FakeClient(fail_exit=True),
    ],
    ids=["start", "update", "exit"],
)
def test_a_failing_sdk_never_breaks_the_block(client: FakeClient) -> None:
    ran = []
    for _ in range(3):
        with Tracer(client).span("stage") as span:
            span.update(output=1)
            ran.append(1)
    assert len(ran) == 3
    assert len(tracing._warned) == 1  # one kind of failure, logged once


def test_a_failing_sdk_does_not_hide_the_error_of_the_block() -> None:
    with pytest.raises(ValueError):
        with Tracer(FakeClient(fail_update=True, fail_exit=True)).span("stage"):
            raise ValueError("real error")


def test_without_a_client_the_block_runs_and_nothing_is_sent() -> None:
    tracer = Tracer(None)
    with tracer.span("stage") as span:
        span.update(output=1)
    assert tracer.enabled is False
    tracer.flush()


def test_flush_shuts_the_client_down_and_survives_its_failure() -> None:
    client = FakeClient()
    Tracer(client).flush()
    assert client.shut_down

    class Broken:
        def shutdown(self) -> None:
            raise RuntimeError("no")

    Tracer(Broken()).flush()


def test_tracing_is_off_with_the_switch_or_with_a_missing_key() -> None:
    keys = {"LANGFUSE_PUBLIC_KEY": "pk-lf-1", "LANGFUSE_SECRET_KEY": "sk-lf-1"}
    assert build_client(make_settings(LANGFUSE_ENABLED=False, **keys)) is None
    assert build_client(make_settings(LANGFUSE_PUBLIC_KEY="pk-lf-1")) is None
    assert build_client(make_settings(LANGFUSE_SECRET_KEY="sk-lf-1")) is None
    assert build_client(make_settings()) is None


def test_a_blank_key_means_not_set_and_the_secret_is_not_shown() -> None:
    assert make_settings(LANGFUSE_PUBLIC_KEY="", LANGFUSE_SECRET_KEY="").LANGFUSE_SECRET_KEY is None
    shown = repr(make_settings(LANGFUSE_SECRET_KEY="sk-lf-secret-value"))
    assert "sk-lf-secret-value" not in shown


def test_the_sample_rate_must_be_between_0_and_1() -> None:
    for bad in (-0.1, 1.5):
        with pytest.raises(ValidationError):
            make_settings(LANGFUSE_SAMPLE_RATE=bad)
    assert make_settings(LANGFUSE_SAMPLE_RATE=0.25).LANGFUSE_SAMPLE_RATE == 0.25


async def test_traced_puts_a_span_around_a_call_and_describes_it() -> None:
    client = FakeClient()

    @tracing.traced(
        "stage",
        as_type="retriever",
        start=lambda a, b=0: {"input": {"a": a}, "metadata": {"b": b}},
        finish=lambda result: {"output": result * 2},
    )
    async def work(a: int, b: int = 0) -> int:
        return a + b

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tracing, "get_tracer", lambda: Tracer(client))
        assert await work(1, b=2) == 3
    span = client.spans[0]
    assert span["start"]["name"] == "stage" and span["start"]["as_type"] == "retriever"
    assert span["start"]["input"] == {"a": 1} and span["start"]["metadata"] == {"b": 2}
    assert span["updates"] == [{"output": 6}]


async def test_traced_does_not_describe_anything_when_tracing_is_off() -> None:
    called: list[str] = []

    def start(*args: Any, **kwargs: Any) -> dict[str, Any]:
        called.append("start")
        return {}

    def finish(result: object) -> dict[str, Any]:
        called.append("finish")
        return {}

    @tracing.traced("stage", start=start, finish=finish)
    async def work() -> str:
        return "result"

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tracing, "get_tracer", lambda: Tracer(None))
        assert await work() == "result"
    assert called == []


async def test_a_describing_function_that_fails_does_not_break_the_call() -> None:
    client = FakeClient()

    def broken(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise ValueError("bad description")

    @tracing.traced("stage", start=broken, finish=broken)
    async def work() -> str:
        return "result"

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tracing, "get_tracer", lambda: Tracer(client))
        assert await work() == "result"
    assert len(client.spans) == 1


async def test_traced_lets_the_error_of_the_call_through_and_marks_the_span() -> None:
    client = FakeClient()

    @tracing.traced("stage")
    async def work() -> None:
        raise LookupError("text of the user")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tracing, "get_tracer", lambda: Tracer(client))
        with pytest.raises(LookupError):
            await work()
    assert "LookupError" in str(client.spans[0]["updates"])
    assert "text of the user" not in str(client.spans[0])


def test_update_current_goes_to_the_open_span_and_survives_a_failure() -> None:
    client = FakeClient()
    Tracer(client).update_current(metadata={"found_by": "both"})
    assert client.current_updates == [{"metadata": {"found_by": "both"}}]
    client.fail_current = True
    Tracer(client).update_current(metadata={"x": 1})
    Tracer(None).update_current(metadata={"x": 1})


def test_attributes_run_the_block_with_or_without_a_client() -> None:
    ran = []
    for tracer in (Tracer(None), Tracer(FakeClient())):
        with tracer.attributes(user_id="u", session_id="s", tags=["ask"], metadata={"t": "1"}):
            ran.append(1)
    assert ran == [1, 1]


def test_an_error_in_the_attributes_block_goes_on() -> None:
    with pytest.raises(ValueError):
        with Tracer(FakeClient()).attributes(user_id="u"):
            raise ValueError("kept")


def test_start_gives_a_span_that_is_ended_by_hand_and_is_not_the_open_one() -> None:
    client = FakeClient()
    tracer = Tracer(client)
    with tracer.span("root"):
        span = tracer.start("llm stream", as_type="generation", model="m")
        assert client.open_spans == ["root"]  # the new span is not the open one
        span.update(output="text")
        span.end()
    record = client.spans[1]
    assert record["start"]["model"] == "m" and record["parent"] == "root"
    assert record["updates"] == [{"output": "text"}] and record["ended"] is True


@pytest.mark.parametrize(
    "client",
    [FakeClient(fail_start=True), FakeClient(fail_update=True), FakeClient(fail_exit=True)],
    ids=["start", "update", "end"],
)
def test_a_span_that_is_ended_by_hand_never_breaks_the_caller(client: FakeClient) -> None:
    span = Tracer(client).start("x")
    span.update(output=1)
    span.end()


def test_without_a_client_start_gives_a_span_that_does_nothing() -> None:
    span = Tracer(None).start("x")
    span.update(output=1)
    span.end()


def test_clip_cuts_long_text_and_can_hide_it_completely() -> None:
    assert Tracer(None, max_chars=100).clip("short") == "short"
    cut = Tracer(None, max_chars=100).clip("x" * 130)
    assert cut.startswith("x" * 100) and cut.endswith("[... 30 more characters]")
    assert Tracer(None, record_prompts=False).clip("secret text") == "[11 characters, not recorded]"


def test_a_score_goes_to_the_span_and_a_failure_of_it_is_ignored() -> None:
    client = FakeClient()
    span = Tracer(client).start("x")
    span.score(name="refusal", value=1.0, data_type="BOOLEAN")
    assert client.spans[0]["scores"] == [{"name": "refusal", "value": 1.0, "data_type": "BOOLEAN"}]
    broken = Tracer(FakeClient(fail_update=True)).start("x")
    broken.score(name="refusal", value=0.0)
    Tracer(None).start("x").score(name="refusal", value=0.0)
