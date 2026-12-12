"""from business address

Revision ID: eac68bb6a04f
Revises: b7b6bfcfc089
Create Date: 2026-12-12 16:39:39.947353

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = 'eac68bb6a04f'
down_revision: str | None = 'b7b6bfcfc089'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('proposals', sa.Column('from_business_address', sqlmodel.sql.sqltypes.AutoString(), nullable=True))


def downgrade() -> None:
    op.drop_column('proposals', 'from_business_address')
