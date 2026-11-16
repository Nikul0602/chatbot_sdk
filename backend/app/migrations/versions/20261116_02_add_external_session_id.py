"""Add bot-scoped anonymous-session identity to conversations."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261116_02"
down_revision: str | None = "20261104_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the nullable anonymous-session ID and lookup index."""
    op.add_column(
        "conversations",
        sa.Column("external_session_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_conversations_external_session_id",
        "conversations",
        ["external_session_id"],
        unique=False,
    )


def downgrade() -> None:
    """Remove the anonymous-session lookup index and column."""
    op.drop_index("ix_conversations_external_session_id", table_name="conversations")
    op.drop_column("conversations", "external_session_id")
