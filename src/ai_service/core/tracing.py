"""Tracing with Langfuse (Day 15): one trace for each request, one span for each stage.

Tracing fails open. It is off when LANGFUSE_ENABLED is false or a key is missing, and every call
into the SDK is wrapped: an error is logged once and then ignored. The SDK sends spans from a
background thread, so a slow or unreachable Langfuse does not slow a request.

    tracer = get_tracer()
    with tracer.span("retrieval", as_type="retriever", input={"query": q}) as span:
        found = await search(q)
        span.update(output={"chunk_ids": [c.id for c in found]})
"""

import functools
import logging
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, ParamSpec, TypeVar

from ai_service.core.config import Settings, get_settings

logger = logging.getLogger("ai_service.tracing")
_warned: set[str] = set()

P = ParamSpec("P")
R = TypeVar("R")


def warn_once(what: str) -> None:
    """Log the first failure of each kind with its traceback, then stay quiet."""
    if what not in _warned:
        _warned.add(what)
        logger.warning("tracing: %s failed; ignoring it (shown once)", what, exc_info=True)


class Span:
    """What a stage sees. With tracing off, or after an error, every method does nothing."""

    def __init__(self, inner: Any | None = None) -> None:
        self._inner = inner

    def update(self, **fields: Any) -> None:
        if self._inner is None:
            return
        try:
            self._inner.update(**fields)
        except Exception:
            warn_once("span update")


class OpenSpan(Span):
    """A span that is ended by hand, for work that does not fit in a `with` block (a streamed
    answer: the block would end at the first byte, and a context cannot be held across it)."""

    def __init__(self, inner: Any | None = None) -> None:
        super().__init__(inner)
        self.meta: dict[str, Any] = {}  # what the code that made the span wants to remember

    def score(self, *, name: str, value: float, data_type: str = "NUMERIC") -> None:
        """A score on this span, for example a yes or no (data_type BOOLEAN: 1 or 0)."""
        if self._inner is None:
            return
        try:
            self._inner.score(name=name, value=value, data_type=data_type)
        except Exception:
            warn_once("score of a span")

    def end(self) -> None:
        if self._inner is None:
            return
        try:
            self._inner.end()
        except Exception:
            warn_once("end of a span")


class Tracer:
    def __init__(
        self, client: Any | None, *, record_prompts: bool = True, max_chars: int = 6000
    ) -> None:
        self._client = client
        self._record_prompts = record_prompts
        self._max_chars = max_chars

    def clip(self, text: str) -> str:
        """Text for a trace: cut to the length limit, or only its size when prompts are off."""
        if not self._record_prompts:
            return f"[{len(text)} characters, not recorded]"
        if len(text) <= self._max_chars:
            return text
        return f"{text[: self._max_chars]} [... {len(text) - self._max_chars} more characters]"

    def start(self, name: str, *, as_type: str = "span", **fields: Any) -> OpenSpan:
        """A span that starts now and is ended with `end()`. Its parent is the span that is
        open now. It does not become the open span itself."""
        if self._client is None:
            return OpenSpan(None)
        try:
            return OpenSpan(self._client.start_observation(name=name, as_type=as_type, **fields))
        except Exception:
            warn_once("start of a span")
            return OpenSpan(None)

    @property
    def enabled(self) -> bool:
        return self._client is not None

    @contextmanager
    def span(
        self,
        name: str,
        *,
        as_type: str = "span",
        input: Any = None,
        metadata: Any = None,
        **fields: Any,
    ) -> Iterator[Span]:
        """A span that ends when the block ends. An exception in the block marks it as an error
        (its type name only, no message) and goes on: tracing never swallows it."""
        manager: Any = None
        inner: Any = None
        if self._client is not None:
            try:
                manager = self._client.start_as_current_observation(
                    name=name, as_type=as_type, input=input, metadata=metadata, **fields
                )
                inner = manager.__enter__()
            except Exception:
                warn_once("start of a span")
                manager = inner = None
        failure: tuple[Any, Any, Any] = (None, None, None)
        try:
            yield Span(inner)
        except BaseException as exc:
            failure = (type(exc), exc, exc.__traceback__)
            if inner is not None:
                try:
                    inner.update(level="ERROR", status_message=type(exc).__name__)
                except Exception:
                    warn_once("span update")
            raise
        finally:
            if manager is not None:
                try:
                    manager.__exit__(*failure)
                except Exception:
                    warn_once("end of a span")

    @contextmanager
    def attributes(
        self,
        *,
        user_id: str | None = None,
        session_id: str | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> Iterator[None]:
        """Puts the user and the conversation on the current span and on every span made
        inside the block. Fails open, like `span`."""
        manager: Any = None
        if self._client is not None:
            try:
                from langfuse import propagate_attributes

                manager = propagate_attributes(
                    user_id=user_id, session_id=session_id, tags=tags, metadata=metadata
                )
                manager.__enter__()
            except Exception:
                warn_once("start of the request attributes")
                manager = None
        try:
            yield
        finally:
            if manager is not None:
                try:
                    manager.__exit__(None, None, None)
                except Exception:
                    warn_once("end of the request attributes")

    def update_current(self, **fields: Any) -> None:
        """Add to the span that is open now (for code deep inside a stage)."""
        if self._client is not None:
            try:
                self._client.update_current_span(**fields)
            except Exception:
                warn_once("update of the current span")

    def flush(self) -> None:
        """Send what is waiting. Called when the app stops, so the last spans are not lost."""
        if self._client is not None:
            try:
                self._client.shutdown()
            except Exception:
                warn_once("flush")


def build_client(settings: Settings) -> Any | None:
    """The Langfuse client, or None when tracing is off or cannot start."""
    if not settings.LANGFUSE_ENABLED:
        return None
    if settings.LANGFUSE_PUBLIC_KEY is None or settings.LANGFUSE_SECRET_KEY is None:
        return None
    try:
        from langfuse import Langfuse
        from opentelemetry.sdk.trace import TracerProvider

        return Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY.get_secret_value(),
            base_url=settings.LANGFUSE_BASE_URL,
            timeout=settings.LANGFUSE_TIMEOUT_SECONDS,
            sample_rate=settings.LANGFUSE_SAMPLE_RATE,
            environment=settings.ENVIRONMENT,
            # a provider of its own: otherwise Langfuse becomes the global one, and the spans that
            # FastAPI makes for itself sit between mine and are dropped, which breaks the tree
            tracer_provider=TracerProvider(),
        )
    except Exception:
        warn_once("start of the client")
        return None


@lru_cache
def get_tracer() -> Tracer:
    settings = get_settings()
    return Tracer(
        build_client(settings),
        record_prompts=settings.LANGFUSE_RECORD_PROMPTS,
        max_chars=settings.LANGFUSE_MAX_TEXT_CHARS,
    )


def _safely(describe: Callable[..., dict[str, Any]] | None, *args: Any, **kwargs: Any) -> Any:
    """What a describing function returns, or None: describing a span must not break a stage."""
    if describe is None:
        return None
    try:
        return describe(*args, **kwargs)
    except Exception:
        warn_once("describing a span")
        return None


def traced(
    name: str,
    *,
    as_type: str = "span",
    start: Callable[..., dict[str, Any]] | None = None,
    finish: Callable[[Any], dict[str, Any]] | None = None,
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    """One span around each call of an async function, without changing its code.

    `start` gets the arguments of the call and returns the span's fields (`input`, `metadata`,
    `model`, ...); `finish` gets the result and returns what to add (`output`, ...). Neither is
    called when tracing is off.
    """

    def decorate(function: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @functools.wraps(function)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            tracer = get_tracer()
            if not tracer.enabled:
                return await function(*args, **kwargs)
            fields = _safely(start, *args, **kwargs) or {}
            with tracer.span(name, as_type=as_type, **fields) as span:
                result = await function(*args, **kwargs)
                done = _safely(finish, result)
                if done:
                    span.update(**done)
                return result

        return wrapper

    return decorate
