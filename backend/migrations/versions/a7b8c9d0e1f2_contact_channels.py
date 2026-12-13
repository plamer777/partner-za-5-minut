"""contact channels list

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-16 10:00:00.000000

The author's single free-text contact becomes a structured list of
{channel type, value} pairs so a card can carry phone + Telegram + more.
Existing contact_text values migrate into one channel row — phone-shaped
strings are typed as phone, @-handles as telegram, the rest as other.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = 'a7b8c9d0e1f2'
down_revision: str | None = 'f6a7b8c9d0e1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "proposals",
        sa.Column(
            "contact_channels", JSONB, nullable=False, server_default="[]"
        ),
    )
    op.execute(
        sa.text(
            "UPDATE proposals SET contact_channels = jsonb_build_array("
            " jsonb_build_object('type', CASE"
            "   WHEN contact_text ~ '^\\+?[\\d\\s()\\-]+$' THEN 'phone'"
            "   WHEN contact_text ~ '^@' THEN 'telegram'"
            "   ELSE 'other' END, 'value', contact_text))"
            " WHERE contact_text IS NOT NULL AND btrim(contact_text) <> ''"
        )
    )
    op.drop_column("proposals", "contact_text")


def downgrade() -> None:
    op.add_column(
        "proposals", sa.Column("contact_text", sa.String(), nullable=True)
    )
    op.drop_column("proposals", "contact_channels")
