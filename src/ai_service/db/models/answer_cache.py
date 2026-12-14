"""AnswerCache database model: an answer of /ask that may be used again (Day 21)."""

import uuid
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from ai_service.db.base import Base, TimestampMixin
from ai_service.db.models.chunk import EMBEDDING_DIMENSIONS


class AnswerCache(Base, TimestampMixin):
    """One answered question of one tenant. It is only used while nothing it depended on
    has changed: the tenant's documents and the way the answer was made."""

    __tablename__ = "answer_cache"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    # changes when a document of the tenant is added, changed or removed
    documents_version: Mapped[str] = mapped_column(String(64), nullable=False)
    # model, prompt version, search settings: another of these gives another answer
    made_with: Mapped[str] = mapped_column(String(200), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        Vector(EMBEDDING_DIMENSIONS).with_variant(JSON(), "sqlite"), nullable=False
    )
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=False
    )

    __table_args__ = (Index("ix_answer_cache_tenant_id_created_at", "tenant_id", "created_at"),)