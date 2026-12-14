"""Application configuration loaded and validated from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Base directory for ai-service
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent


class ModelPrice(BaseModel):
    """USD per 1,000,000 tokens."""

    input: float = Field(default=0.0, ge=0)  # new (uncached) input
    output: float = Field(default=0.0, ge=0)
    cache_read: float = Field(default=0.0, ge=0)  # input served from the provider's cache
    cache_write: float = Field(default=0.0, ge=0)  # input written to the cache (extra on Anthropic)


class Settings(BaseSettings):
    # Application settings with strict environment choices
    ENVIRONMENT: Literal["development", "staging", "production", "testing"] = "development"
    DEBUG: bool = True
    PROJECT_NAME: str = "ai-service"
    API_V1_PREFIX: str = "/api/v1"

    # Strictly required: No defaults. Must come from .env or environment
    SECRET_KEY: str = Field(
        ...,
        min_length=32,
        description="Secret key for JWT generation; must be at least 32 characters.",
    )
    DATABASE_URL: str = Field(
        ...,
        description="Async database connection URL, e.g. postgresql+asyncpg://...",
    )

    # Security settings
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=1440, gt=0)

    # Optional / Test settings
    TEST_DATABASE_URL: str = "sqlite+aiosqlite:///:memory:"

    # Uploads & Limits (bytes, must be positive)
    MAX_UPLOAD_SIZE_BYTES: int = Field(default=20 * 1024 * 1024, gt=0)

    # Browser origins allowed to call the API, as a JSON list in .env, e.g. ["http://localhost:3000"].
    # Empty means no CORS middleware at all.
    CORS_ORIGINS: list[str] = Field(default_factory=list)

    # LLM providers. Both speak the OpenAI chat-completions protocol, so one SDK serves both.
    # "hosted" = Gemini by default; "local" = Ollama. Nothing is required to start the service:
    # a missing hosted key only fails when someone calls /chat or /extract.
    LLM_API_KEY: SecretStr | None = None
    LLM_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    LLM_MODEL: str = ""
    # "hosted_large" = a second, stronger model on the same hosted API (same key and base URL).
    # /route sends unclear requests to it when LLM_LARGE_MODEL is set; empty = use "hosted".
    LLM_LARGE_MODEL: str = ""
    LLM_LARGE_REQUESTS_PER_MINUTE: int = Field(default=0, ge=0)  # its own quota (0 = no limit)
    LOCAL_LLM_BASE_URL: str = "http://localhost:11434/v1"
    LOCAL_LLM_MODEL: str = "gemma3:270m"
    # /summarise refuses a document longer than this (the whole text goes into one model call).
    SUMMARISE_MAX_DOCUMENT_CHARS: int = Field(default=30000, gt=0)
    LLM_TIMEOUT_SECONDS: float = Field(default=60.0, gt=0)
    LLM_MAX_OUTPUT_TOKENS: int = Field(default=2000, gt=0)
    # The /chat system prompt is a registry prompt: prompts/<name>/<version>.md. "chat_basic" is one
    # line; "chat_system" is a long, stable handbook that the provider caches (cheaper, faster).
    CHAT_PROMPT_NAME: str = "chat_basic"
    CHAT_PROMPT_VERSION: str = "v1"
    # How many of the latest stored messages are sent to the model on each turn.
    CHAT_HISTORY_LIMIT: int = Field(default=20, ge=1)
    # Tools (Day 16): how many rounds of tool calls one answer may take.
    CHAT_TOOL_MAX_ROUNDS: int = Field(default=4, ge=1, le=10)
    # Day 17: where /chat gets its document tools. "mcp" needs the HTTP MCP server running.
    CHAT_TOOLS_SOURCE: Literal["local", "mcp"] = "local"
    # Day 19: after each /chat message, remember facts about the user. It costs at least
    # one more model call per message.
    MEMORY_ENABLED: bool = True
    # Day 20: the most tokens /chat and /ask may put into one request (my own count,
    # see scripts/day20_token_check.py). 0 = no limit, as before.
    CONTEXT_MAX_TOKENS: int = Field(default=0, ge=0)

    # Embeddings (Day 10)
    JINA_API_KEY: SecretStr | None = None
    JINA_EMBEDDING_MODEL: str = "jina-embeddings-v3"
    JINA_EMBEDDING_URL: str = "https://api.jina.ai/v1/embeddings"
    # The ingestion job's batches and pace (Day 11), the values of my Day 9 run, a little under
    # the limits of my key then (100,000 tokens and 100 requests a minute). Per process.
    JINA_BATCH_TEXTS: int = Field(default=32, ge=1)
    JINA_BATCH_TOKENS: int = Field(default=12_000, ge=1)
    JINA_TOKENS_PER_MINUTE: int = Field(default=90_000, ge=1)
    JINA_REQUESTS_PER_MINUTE: int = Field(default=90, ge=1)

    # Which store `POST /search` reads and document deletion cleans (Day 10, task 5). PostgreSQL
    # stays the main copy: before switching to qdrant, run scripts/copy_to_qdrant.py.
    VECTOR_STORE: Literal["pgvector", "qdrant"] = "pgvector"

    # How /search and /ask find chunks (Day 13, task 1). "vector": by meaning only, as before.
    # "hybrid": by meaning and by words, merged with RRF. The keyword search always reads
    # PostgreSQL, also when the vector store is Qdrant.
    SEARCH_MODE: Literal["vector", "hybrid"] = "hybrid"
    # how many results each of the two searches gives to the merge
    HYBRID_CANDIDATES: int = Field(default=50, ge=1, le=100)

    # A second stage that re-orders the candidates (Day 13, task 2). "none": keep their order.
    RERANKER: Literal["none", "cohere", "bge"] = "none"
    COHERE_API_KEY: SecretStr | None = None
    # how many candidates the re-ranker reads before the best ones are kept
    RERANK_CANDIDATES: int = Field(default=50, ge=1, le=100)
    COHERE_RERANK_MODEL: str = "rerank-v5.0-fast"
    COHERE_RERANK_URL: str = "https://api.cohere.com/v2/rerank"
    # how long the search waits for the re-ranker before it keeps its own order
    RERANK_TIMEOUT_SECONDS: float = Field(default=3.0, gt=0)
    # RERANKER=bge runs this model on this computer. It must already be downloaded, and it
    # needs torch and transformers. About 3 GB of RAM. On my processor it needed about 1.3 s
    # for each passage of 325 tokens, so with the two values above it always runs out of time.
    BGE_RERANK_MODEL: str = "BAAI/bge-reranker-v2-m3"
    BGE_RERANK_REVISION: str = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
    # a longer question and passage together are cut to this many tokens
    BGE_MAX_LENGTH: int = Field(default=512, ge=16, le=8192)
    # passages scored at once; after a time-out the model still finishes the current batch
    BGE_BATCH_SIZE: int = Field(default=8, ge=1)

    # Query transformation before the search (Day 13, task 3). Each needs a model call.
    QUERY_REWRITE: bool = False  # clean up the question: typos, abbreviations, filler words
    MULTI_QUERY: bool = False  # also search other wordings of it, merged with RRF
    MULTI_QUERY_VARIANTS: int = Field(default=3, ge=1, le=5)
    # how long the search waits for such a call before it uses the question as it is
    QUERY_TRANSFORM_TIMEOUT_SECONDS: float = Field(default=5.0, gt=0)

    # Qdrant, the second vector store (Day 10, task 5)
    # 127.0.0.1, not "localhost": Qdrant is published on IPv4 only. On my Windows machine
    # "localhost" tries ::1 first, and that cost about 260 ms on every request (qdrant-client did
    # not reuse connections to localhost). Docker Compose sets http://qdrant:6333 for the API.
    QDRANT_URL: str = "http://127.0.0.1:6333"
    QDRANT_COLLECTION: str = "chunks"

    # Redis holds the job queue of the ingestion worker (Day 11). 6380 is the compose Redis seen
    # from my machine; inside Docker Compose the API and the worker get redis://redis:6379/0.
    REDIS_URL: str = "redis://127.0.0.1:6380/0"

    # The ingestion job (Day 11). A job may wait minutes for the embedding limits, so its time
    # limit is far above ARQ's default of 300 s. MAX_TRIES counts the first attempt too.
    INGEST_TIMEOUT_SECONDS: int = Field(default=1800, ge=1)
    INGEST_MAX_TRIES: int = Field(default=4, ge=1)
    WORKER_MAX_JOBS: int = Field(default=2, ge=1)

    # Chunking (Day 11). Sizes are content tokens of the BGE-M3 tokenizer. These are starting
    # values; Day 12 compares settings on real questions. TOKENIZER_PATH: the tokenizer.json to
    # use; empty means the copy in this machine's Hugging Face cache.
    # auto: the Markdown chunker for .md files, the recursive one for PDF and text files
    CHUNK_STRATEGY: Literal["auto", "fixed", "recursive", "markdown"] = "auto"
    CHUNK_MAX_TOKENS: int = Field(default=400, ge=1)
    CHUNK_OVERLAP_TOKENS: int = Field(default=60, ge=0)
    TOKENIZER_PATH: str | None = None
    # Task 3: put "document title > section path" before each chunk when it is embedded.
    CHUNK_CONTEXT_HEADERS: bool = False

    # Second provider (Day 6). The SDKs' own retries are switched off: our wrapper retries, so
    # the numbers below are the only retry settings and the calls do not multiply.
    ANTHROPIC_API_KEY: SecretStr | None = None
    ANTHROPIC_MODEL: str = ""
    # When a backend keeps failing (rate limit, overload, timeout), answer from this one instead.
    LLM_FALLBACK_BACKEND: Literal["hosted", "local", "anthropic"] | None = None
    LLM_RETRY_ATTEMPTS: int = Field(default=3, ge=1)  # tries per backend, the first one included
    LLM_RETRY_BASE_DELAY_SECONDS: float = Field(default=1.0, ge=0)
    LLM_RETRY_MAX_DELAY_SECONDS: float = Field(default=20.0, ge=0)
    LLM_RETRY_TOTAL_SECONDS: float = Field(default=90.0, gt=0)  # stop retrying after this long
    # Calls in flight at once, per backend, and calls per minute (0 = no limit). The free Gemini
    # tier allows 15 per minute, so a batch of inputs must not be sent all at once.
    LLM_MAX_CONCURRENCY: int = Field(default=4, ge=1)
    LLM_REQUESTS_PER_MINUTE: int = Field(default=0, ge=0)

    # USD per 1,000,000 tokens, by model name. Copied from the providers' price pages (checked
    # 2026-11): they change, so override this with LLM_PRICES='{"model": {...}}' when they do.
    # A model that is not listed is logged with cost = null; it never breaks a request.
    LLM_PRICES: dict[str, ModelPrice] = Field(
        default_factory=lambda: {
            # Standard (paid) price. The free tier does not bill, so this is the cost it would have.
            "gemini-3.1-flash-lite": ModelPrice(input=0.25, output=1.50, cache_read=0.025),
            # the "large" model of the Day 8 router; its output price includes thinking tokens
            "gemini-3-flash-preview": ModelPrice(input=0.50, output=3.00, cache_read=0.05),
            "gemma3:270m": ModelPrice(),  # local: no per-token price
        }
    )
    # Day 15: tracing with Langfuse. Off when LANGFUSE_ENABLED is false or a key is missing;
    # request never fails because of it. The SDK does not read this class, so core/tracing.py
    # passes these values to it.
    LANGFUSE_ENABLED: bool = True
    LANGFUSE_PUBLIC_KEY: str | None = None
    LANGFUSE_SECRET_KEY: SecretStr | None = None
    LANGFUSE_BASE_URL: str = "http://localhost:3001"
    # the share of requests whose trace is sent: 1.0 is all, 0.1 is one in ten
    LANGFUSE_SAMPLE_RATE: float = Field(default=1.0, ge=0, le=1)
    LANGFUSE_TIMEOUT_SECONDS: int = Field(default=5, ge=1)
    # the prompts sent to the model and its answers go into the traces (cut to this many
    # characters each), because without them a bad answer cannot be explained. Set it to false
    # where a trace must not hold what a user or a document said.
    LANGFUSE_RECORD_PROMPTS: bool = True
    LANGFUSE_MAX_TEXT_CHARS: int = Field(default=6000, ge=100)
    # Day 21: /ask may answer a question again from its saved answer (same tenant, same
    # documents). Off by default: a wrong hit looks as sure as a right answer.
    ASK_CACHE_ENABLED: bool = False
    ASK_CACHE_THRESHOLD: float = Field(default=0.97, ge=0, le=1)
    # Day 21: what one tenant may use in a day (UTC), from llm_calls. 0 = no limit.
    TENANT_DAILY_TOKEN_LIMIT: int = Field(default=0, ge=0)
    TENANT_DAILY_COST_LIMIT_USD: float = Field(default=0.0, ge=0)

    @field_validator(
        "LLM_API_KEY",
        "ANTHROPIC_API_KEY",
        "JINA_API_KEY",
        "COHERE_API_KEY",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "TOKENIZER_PATH",
        "LLM_FALLBACK_BACKEND",
        mode="before",
    )
    @classmethod
    def blank_means_not_set(cls, v: object) -> object:
        # `KEY=` in a .env file arrives as "", which is "not configured", not an empty key
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        valid_prefixes = ("postgresql+asyncpg://", "sqlite+aiosqlite://")
        if not any(v.startswith(prefix) for prefix in valid_prefixes):
            raise ValueError(f"DATABASE_URL must start with one of {valid_prefixes}. Got: {v}")
        return v

    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
