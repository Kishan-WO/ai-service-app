"""full text index on chunks

Revision ID: dc9c9cd03744
Revises: 3951de4daf53
Create Date: 2026-11-30 16:57:25.374043

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'dc9c9cd03744'
down_revision: Union[str, Sequence[str], None] = '3951de4daf53'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Day 13: the keyword search. An index on an expression, so no column and no row changes.
    # The search must use exactly this expression, or PostgreSQL will not use the index.
    op.create_index(
        "ix_chunks_text_fts",
        "chunks",
        [sa.text("to_tsvector('english', replace(text, '.', ' '))")],
        postgresql_using="gin",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_chunks_text_fts", table_name="chunks")
