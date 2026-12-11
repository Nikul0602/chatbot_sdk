"""Add durable conversation-scoped idempotency for chat sends."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261211_04"
down_revision: str | None = "20261203_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_requests",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("lease_id", sa.Uuid(), nullable=True),
        sa.Column("lease_expires_at", sa.BigInteger(), nullable=True),
        sa.Column("user_message_id", sa.Uuid(), nullable=True),
        sa.Column("assistant_message_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assistant_message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("conversation_id", "request_id"),
    )
    op.create_index("ix_chat_requests_user_message_id", "chat_requests", ["user_message_id"])
    op.create_index(
        "ix_chat_requests_assistant_message_id", "chat_requests", ["assistant_message_id"]
    )


def downgrade() -> None:
    op.drop_table("chat_requests")
