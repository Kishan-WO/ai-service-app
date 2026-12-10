"""Request and response schemas for /agent (Day 18, task 5)."""

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class AgentRunRequest(BaseModel):
    question: str = Field(max_length=2000, description="What the agent should do")

    @field_validator("question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The question must not be empty.")
        return value


class DecisionRequest(BaseModel):
    approve: bool = Field(description="true runs the waiting action; false refuses it")


class PendingCallResponse(BaseModel):
    """What waits for a yes or a no: exactly what will run if the answer is yes."""

    id: str
    tool: str
    arguments: dict[str, Any] | None


class ActionResponse(BaseModel):
    step: int
    tool: str
    ok: bool


class AgentRunResponse(BaseModel):
    run_id: uuid.UUID
    status: Literal["waiting_for_approval", "done"]
    pending: list[PendingCallResponse] = []
    answer: str | None = None
    stop_reason: str | None = None
    steps: int = 0
    model_calls: int = 0
    cost_usd: str | None = None
    actions: list[ActionResponse] = []
