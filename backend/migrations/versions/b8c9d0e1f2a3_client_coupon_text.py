"""client-facing coupon text

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-16 18:45:00.000000

Two audiences read the offer: the partner (pitch, may reference the
mechanic) and the partner's client (coupon — plain benefit only).
Adds mechanics.client_offer_examples for client wording presets and
proposals.coupon_text for the editable client-facing text.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = 'b8c9d0e1f2a3'
down_revision: str | None = 'a7b8c9d0e1f2'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "mechanics",
        sa.Column(
            "client_offer_examples", JSONB, nullable=False, server_default="[]"
        ),
    )
    op.add_column(
        "proposals",
        sa.Column("coupon_text", sa.String(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("proposals", "coupon_text")
    op.drop_column("mechanics", "client_offer_examples")
