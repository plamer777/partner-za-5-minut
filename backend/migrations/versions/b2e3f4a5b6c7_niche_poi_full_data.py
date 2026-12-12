"""niche poi full data

Revision ID: b2e3f4a5b6c7
Revises: a1f2c3d4e5f6
Create Date: 2026-12-14 18:30:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'b2e3f4a5b6c7'
down_revision: str | None = 'a1f2c3d4e5f6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('niche_pois', sa.Column('osm_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    op.add_column('niche_pois', sa.Column('name', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    op.add_column('niche_pois', sa.Column('tags', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('niche_pois', 'tags')
    op.drop_column('niche_pois', 'name')
    op.drop_column('niche_pois', 'osm_id')
