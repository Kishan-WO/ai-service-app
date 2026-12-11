"""The shape the model must return when it looks for things to remember (Day 19)."""

from typing import Literal

from pydantic import BaseModel, Field

MemoryCategory = Literal["role", "preference", "project", "other"]


class MemoryCandidate(BaseModel):
    """One fact that may be worth remembering. Nothing is stored yet."""

    fact: str = Field(description="One short sentence about the user, starting with 'User'")
    category: MemoryCategory = Field(
        description="role: who the user is. preference: how they like things. "
        "project: what they are working on. other: any other lasting fact."
    )


class MemoryCandidates(BaseModel):
    memories: list[MemoryCandidate] = Field(
        description="Facts worth remembering. An empty list when there are none."
    )