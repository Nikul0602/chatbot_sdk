"""Add nullable embedding configuration fingerprint to knowledge documents."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261220_05"
down_revision: str | None = "20261211_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable embedding_fingerprint column for vector-space compatibility checks."""
    op.add_column(
        "knowledge_documents",
        sa.Column("embedding_fingerprint", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    """Remove embedding_fingerprint column from knowledge_documents."""
    op.drop_column("knowledge_documents", "embedding_fingerprint")
