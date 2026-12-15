"""Request shape for the Day 22 Study Material Assistant."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ai_service.services.llm import Backend


class StudyQuestionRequest(BaseModel):
    question: str = Field(max_length=1000, description="The student's study question")
    conversation_id: uuid.UUID | None = None
    course: str | None = Field(default=None, max_length=120)
    response_language: Literal["english", "hindi", "hinglish"] | None = None
    limit: int = Field(default=5, ge=1, le=20)
    backend: Backend = "hosted"
    mode: Literal["vector", "hybrid"] | None = None

    @field_validator("question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The question must not be empty.")
        return value
