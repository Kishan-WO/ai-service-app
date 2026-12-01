"""BAAI/bge-reranker-v2-m3 run on this computer, as a Reranker (Day 13, task 2).

It needs torch, transformers and model files that are already on this computer: the app
downloads nothing.

Scoring is slow on a processor, so two things matter:
- it runs in a thread, and when rerank() stops waiting, the thread stops after the batch it
  is on, instead of using the processor to the end;
- only one question is scored at a time. Another one meanwhile fails at once, and rerank()
  keeps its search order, instead of waiting in a queue.
"""

import asyncio
import importlib.util
import threading
from collections.abc import Callable, Sequence
from functools import lru_cache

from ai_service.services.rerank import Ranked

# one batch of texts for one question -> one score for each, higher is more relevant
Scorer = Callable[[str, Sequence[str]], list[float]]


class BgeBusyError(Exception):
    """Another question is being scored (or the model is still being loaded)."""


class BgeStoppedError(Exception):
    """Nobody waits for the answer any more."""


def can_run(model_name: str, revision: str) -> bool:
    """Are the packages installed and the model's weights on this computer? Loads nothing."""
    if not all(importlib.util.find_spec(name) for name in ("torch", "transformers")):
        return False
    from huggingface_hub import try_to_load_from_cache

    # a path when the file is there; None or a marker object when it is not
    return isinstance(
        try_to_load_from_cache(model_name, "model.safetensors", revision=revision), str
    )


def load_scorer(model_name: str, revision: str, max_length: int) -> Scorer:
    """Load the model from this computer's Hugging Face cache. Blocking, and slow."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_name, revision=revision, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        model_name,
        revision=revision,
        local_files_only=True,
        trust_remote_code=False,
        dtype=torch.float32,
    )
    model.eval()

    def score(question: str, texts: Sequence[str]) -> list[float]:
        inputs = tokenizer(
            [[question, text] for text in texts],
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        )
        with torch.inference_mode():
            logits = model(**inputs).logits.view(-1)
        found: list[float] = torch.sigmoid(logits).tolist()  # 0 to 1
        return found

    return score


class BgeReranker:
    def __init__(self, load: Callable[[], Scorer], *, batch_size: int) -> None:
        self._load = load
        self._batch_size = batch_size
        self._scorer: Scorer | None = None  # loaded by the first question, then kept
        self._one_at_a_time = threading.Lock()

    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        stop = threading.Event()
        try:
            return await asyncio.to_thread(self._rank, question, list(texts), top_n, stop)
        except asyncio.CancelledError:  # the time limit, or the client left
            stop.set()
            raise

    def _rank(
        self, question: str, texts: list[str], top_n: int, stop: threading.Event
    ) -> list[Ranked]:
        if not self._one_at_a_time.acquire(blocking=False):
            raise BgeBusyError
        try:
            if self._scorer is None:
                # a load is finished and kept even if this question has given up on it
                self._scorer = self._load()
            scores: list[float] = []
            for start in range(0, len(texts), self._batch_size):
                if stop.is_set():
                    raise BgeStoppedError
                scores.extend(self._scorer(question, texts[start : start + self._batch_size]))
        finally:
            self._one_at_a_time.release()
        best = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:top_n]
        return [Ranked(index, scores[index]) for index in best]


@lru_cache
def bge_reranker(model_name: str, revision: str, max_length: int, batch_size: int) -> BgeReranker:
    """One for the whole process: the model is loaded once and takes about 3 GB of RAM."""
    return BgeReranker(lambda: load_scorer(model_name, revision, max_length), batch_size=batch_size)
