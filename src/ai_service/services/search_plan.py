"""What to search for a question, for POST /search and POST /ask (Day 13, task 3).

With the flags off, that is the question itself. QUERY_REWRITE searches a cleaned-up
version of it; MULTI_QUERY searches other wordings as well. Anything that goes wrong with
these extras leaves them out: the question can always be searched as it is.
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ai_service.core.config import Settings
from ai_service.services.llm import CallContext, LLMClient
from ai_service.services.query_transform import query_variants, rewrite_query
from ai_service.services.retrieval import Wording
from ai_service.services.search_service import EmbeddingServiceError

logger = logging.getLogger("ai_service.query")

Embed = Callable[[str], Awaitable[list[float]]]


@dataclass(frozen=True)
class SearchPlan:
    question: str  # the main text to search
    vector: list[float]  # its vector
    other_wordings: tuple[Wording, ...] = ()


async def plan_search(
    question: str,
    *,
    embed: Embed,
    model: Callable[[], LLMClient],
    context: CallContext,
    settings: Settings,
    may_rewrite: bool = True,
) -> SearchPlan:
    """`model` is called only when a flag needs a model. `may_rewrite` is False when the
    question was rewritten already (a follow-up in /ask): not twice for one text."""
    timeout = settings.QUERY_TRANSFORM_TIMEOUT_SECONDS
    searched = question
    if settings.QUERY_REWRITE and may_rewrite:
        searched = await rewrite_query(question, client=model(), context=context, timeout=timeout)

    vector: list[float] | None = None
    if searched != question:
        try:
            vector = await embed(searched)
        except EmbeddingServiceError:
            logger.warning("the rewritten query could not be embedded: searching as asked")
            searched = question
    if vector is None:
        vector = await embed(question)  # if this fails, the request fails, as before

    if not settings.MULTI_QUERY:
        return SearchPlan(searched, vector)
    texts = await query_variants(
        searched,
        count=settings.MULTI_QUERY_VARIANTS,
        client=model(),
        context=context,
        timeout=timeout,
    )
    if searched != question:
        # with multi-query, the question itself is always one of the searches
        texts = [question, *(t for t in texts if t.casefold() != question.casefold())]
    wordings: list[Wording] = []
    for text in texts:
        try:
            wordings.append(Wording(text, await embed(text)))
        except EmbeddingServiceError:
            logger.warning("one wording could not be embedded: it is left out")
    return SearchPlan(searched, vector, tuple(wordings))
