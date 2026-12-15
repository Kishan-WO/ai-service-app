"""stored search column on chunks

Revision ID: e6f9b2c4d013
Revises: d5e8a1b3c902
Create Date: 2026-12-15 12:00:00.000000

Day 21, task 2: the load test showed that keyword search spent most of its time turning the
text of every matching chunk into search words again, to rank it. Now PostgreSQL stores them
in a column it keeps up to date itself.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e6f9b2c4d013"
down_revision: Union[str, Sequence[str], None] = "d5e8a1b3c902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "ALTER TABLE chunks ADD COLUMN text_search tsvector "
        "GENERATED ALWAYS AS (to_tsvector('english', replace(text, '.', ' '))) STORED"
    )
    op.create_index("ix_chunks_text_search", "chunks", ["text_search"], postgresql_using="gin")
    op.drop_index("ix_chunks_text_fts", table_name="chunks")


def downgrade() -> None:
    """Downgrade schema."""
    op.create_index(
        "ix_chunks_text_fts",
        "chunks",
        [sa.text("to_tsvector('english', replace(text, '.', ' '))")],
        postgresql_using="gin",
    )
    op.drop_index("ix_chunks_text_search", table_name="chunks")
    op.drop_column("chunks", "text_search")
