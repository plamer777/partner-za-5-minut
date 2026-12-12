"""coupon presets and partner contacts

Revision ID: b7b6bfcfc089
Revises: 69f6472329a4
Create Date: 2026-12-12 16:09:53.556862

"""
from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'b7b6bfcfc089'
down_revision: str | None = '69f6472329a4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('proposals', sa.Column('font', sqlmodel.sql.sqltypes.AutoString(), server_default='sans', nullable=False))
    op.add_column('proposals', sa.Column('frame', sqlmodel.sql.sqltypes.AutoString(), server_default='classic', nullable=False))
    op.add_column('proposals', sa.Column('to_business_contacts', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('proposals', 'to_business_contacts')
    op.drop_column('proposals', 'frame')
    op.drop_column('proposals', 'font')
