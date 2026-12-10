"""Memory database model: one fact the assistant remembers about a user (Day 19)."""

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from ai_service.db.base import Base, TimestampMixin
from ai_service.db.models.chunk import EMBEDDING_DIMENSIONS


class Memory(Base, TimestampMixin):
    """A fact about one user, with the vector used to find it again.

    A fact that changes is not edited: a new row is added and the old row points to it
    through `superseded_by`. So the current memories are the rows where it is empty.
    """

    __tablename__ = "memories"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    fact: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        Vector(EMBEDDING_DIMENSIONS).with_variant(JSON(), "sqlite"), nullable=False
    )
    embedding_model: Mapped[str] = mapped_column(String(100), nullable=False)
    # The message the fact came from. Deleting the conversation keeps the memory.
    source_message_id: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    # The newer memory that replaced this one. CASCADE: when a user deletes a fact, its older
    # versions go too, so an old version can never come back to life.
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memories.id", ondelete="CASCADE"), nullable=True, index=True
    )

    __table_args__ = (Index("ix_memories_tenant_id_user_id", "tenant_id", "user_id"),)
