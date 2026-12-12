"""drop geo_cache table — the response cache moved to Redis

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-12 21:30:00.000000

geo_cache held provider response blobs with no eviction — the table
grew unbounded. RedisGeoCache replaces it with self-expiring keys
(fresh TTL + stale window).

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd4e5f6a7b8c9'
down_revision: str | None = 'c3d4e5f6a7b8'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(op.f('ix_geo_cache_cache_key'), table_name='geo_cache')
    op.drop_table('geo_cache')


def downgrade() -> None:
    op.create_table(
        'geo_cache',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cache_key', sa.String(), nullable=False),
        sa.Column('payload', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('cache_key'),
    )
    op.create_index(
        op.f('ix_geo_cache_cache_key'), 'geo_cache', ['cache_key'], unique=True
    )
