"""Cohere's re-rank API as a Reranker (Day 13, task 2).

The request and the answer are as in https://docs.cohere.com/reference/rerank
(read 2026-11-30). Nothing is retried: a re-ranker that is late is not worth waiting for,
and rerank() then keeps the order of the search. The key and the texts are never logged.
"""

import logging
from collections.abc import Sequence

import httpx
from pydantic import SecretStr

from ai_service.services.rerank import Ranked

logger = logging.getLogger("ai_service.rerank")


class CohereReranker:
    def __init__(
        self, http: httpx.AsyncClient, *, api_key: SecretStr, model: str, url: str
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._model = model
        self._url = url

    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        """One request. The best `top_n` of the texts, best first, as Cohere sends them."""
        response = await self._http.post(
            self._url,
            headers={"Authorization": f"Bearer {self._api_key.get_secret_value()}"},
            json={
                "model": self._model,
                "query": question,
                "documents": list(texts),
                "top_n": top_n,
            },
        )
        if response.status_code != 200:
            # the number says what is wrong: 401 the key, 429 too many requests
            logger.warning("cohere re-rank refused: HTTP %d", response.status_code)
        response.raise_for_status()
        return [
            Ranked(index=int(item["index"]), score=float(item["relevance_score"]))
            for item in response.json()["results"]
        ]
