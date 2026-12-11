"""AgentRun database model: an agent run that waits for a person (Day 19, task 7)."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from ai_service.db.base import Base, TimestampMixin


class AgentRun(Base, TimestampMixin):
    """Only runs that wait are kept, so that they can still be answered after a restart.

    The state of the agent itself is in LangGraph's own checkpoint tables. This row says whose
    run it is and what it is waiting for.
    """

    __tablename__ = "agent_runs"

    run_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # the calls that wait for a yes or a no, and the seconds the run has left
    waiting_for: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=False
    )
