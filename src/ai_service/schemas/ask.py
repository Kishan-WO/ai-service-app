"""Request and citation schemas for POST /ask (Day 12, task 1)."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ai_service.services.llm import Backend


class AskRequest(BaseModel):
    question: str = Field(max_length=1000, description="The user's question")
    conversation_id: uuid.UUID | None = Field(
        default=None, description="Omit to start a new conversation"
    )
    limit: int = Field(default=5, ge=1, le=20, description="How many chunks to retrieve")
    backend: Backend = Field(default="hosted", description="Which model answers")
    mode: Literal["vector", "hybrid"] | None = Field(
        default=None, description="How to search. Left out: the server's SEARCH_MODE"
    )

    @field_validator("question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The question must not be empty.")
        return value


class Citation(BaseModel):
    number: int = Field(ge=1, description="The [n] used in the answer")
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    page_start: int | None = None
    page_end: int | None = None
