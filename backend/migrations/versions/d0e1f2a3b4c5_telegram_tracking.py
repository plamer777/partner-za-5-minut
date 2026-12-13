"""telegram tracking subscriptions

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-12-19 21:00:00.000000

The creator can follow a card from a Telegram bot: a new read-level
track_code on proposals authorises subscription and status lookups
(unlike manage_key it grants no edit rights), and telegram_subscriptions
binds chats to proposals. The (proposal, chat) unique pair makes
re-subscribing idempotent — the race resolves in the database.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd0e1f2a3b4c5'
down_revision: str | None = 'c9d0e1f2a3b4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "proposals", sa.Column("track_code", sa.String(length=16), nullable=True)
    )
    op.execute(
        sa.text(
            "UPDATE proposals SET track_code = substr(md5(random()::text), 1, 8)"
            " WHERE track_code IS NULL"
        )
    )
    op.create_index(
        "ix_proposals_track_code", "proposals", ["track_code"], unique=True
    )
    op.create_table(
        "telegram_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "proposal_id",
            sa.String(),
            sa.ForeignKey("proposals.id"),
            nullable=False,
        ),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("proposal_id", "chat_id", name="uq_tracking_pair"),
    )
    op.create_index(
        "ix_telegram_subscriptions_proposal_id",
        "telegram_subscriptions",
        ["proposal_id"],
    )
    op.create_index(
        "ix_telegram_subscriptions_chat_id",
        "telegram_subscriptions",
        ["chat_id"],
    )


def downgrade() -> None:
    op.drop_table("telegram_subscriptions")
    op.drop_index("ix_proposals_track_code", table_name="proposals")
    op.drop_column("proposals", "track_code")
