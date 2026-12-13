"""Paired offer presets per fit slot

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-12-19 19:10:00.000000

Offer suggestions become paired presets ({offer, coupon}): one pick
fills both the partner-facing offer and the client-facing coupon text,
so the two can never diverge. Presets move to the fit_mechanics slot —
mechanic-level wording is generic and leaks foreign products into the
pair (a dentistry must not offer "бесплатный десерт"). The two split
columns on mechanics are replaced by one paired list kept as fallback.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = 'c9d0e1f2a3b4'
down_revision: str | None = 'b8c9d0e1f2a3'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'fit_mechanics',
        sa.Column('offer_presets', JSONB, server_default='[]', nullable=False),
    )
    op.add_column(
        'mechanics',
        sa.Column('offer_presets', JSONB, server_default='[]', nullable=False),
    )
    op.drop_column('mechanics', 'offer_examples')
    op.drop_column('mechanics', 'client_offer_examples')


def downgrade() -> None:
    op.add_column(
        'mechanics',
        sa.Column('client_offer_examples', JSONB, server_default='[]', nullable=False),
    )
    op.add_column(
        'mechanics',
        sa.Column('offer_examples', JSONB, server_default='[]', nullable=False),
    )
    op.drop_column('mechanics', 'offer_presets')
    op.drop_column('fit_mechanics', 'offer_presets')
