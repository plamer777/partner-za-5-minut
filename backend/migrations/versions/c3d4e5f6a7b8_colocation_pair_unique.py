"""colocation pair unique constraint

Revision ID: c3d4e5f6a7b8
Revises: b2e3f4a5b6c7
Create Date: 2026-12-12 21:00:00.000000

The natural key of a measurement is (from_slug, to_slug, city) — the
upsert relies on it being unique so concurrent refreshes can't produce
duplicate rows.

"""
from collections.abc import Sequence

from alembic import op

revision: str = 'c3d4e5f6a7b8'
down_revision: str | None = 'b2e3f4a5b6c7'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        'uq_niche_colocations_pair_city',
        'niche_colocations',
        ['from_slug', 'to_slug', 'city'],
    )


def downgrade() -> None:
    op.drop_constraint(
        'uq_niche_colocations_pair_city', 'niche_colocations', type_='unique'
    )
