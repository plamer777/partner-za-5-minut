"""mechanic offer examples

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-15 21:45:00.000000

"""
import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = 'e5f6a7b8c9d0'
down_revision: str | None = 'd4e5f6a7b8c9'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Same variants the seeder reads from catalog.json — backfilled here so
# existing databases get the presets without a manual reseed.
OFFER_EXAMPLES = {
    "gift-check": [
        "сертификат 300–500 ₽",
        "мини-подарок к любому чеку",
        "комплимент к заказу",
        "пробник продукта к покупке",
    ],
    "cross-coupons": [
        "скидка 10–15% по купону партнёра",
        "купон на бесплатный десерт или услугу",
        "скидка на следующий визит по купону",
    ],
    "ref-bonus": [
        "скидка 10% по промокоду партнёра",
        "бонус 300 ₽ клиенту, пришедшему от партнёра",
        "накопительный бонус за каждого клиента партнёра",
    ],
    "joint-event": [
        "совместный вечер для клиентов, затраты 50/50",
        "мастер-класс для клиентов партнёра",
        "дегустация или открытый урок для общей аудитории",
    ],
    "gift-cert": [
        "комиссия 10% с каждого проданного сертификата",
        "взаимная продажа сертификатов на кассе",
        "сертификат партнёра в подарок крупным клиентам",
    ],
    "welcome-pack": [
        "мини-подарок или скидка 15% в welcome-пакете",
        "образец продукта в пакете новичка",
        "флаер с промокодом в welcome-наборе",
    ],
    "bundle": [
        "комплект из наших услуг со скидкой 15%",
        "совместный бокс или набор по специальной цене",
        "пакет «услуга + продукт партнёра»",
    ],
    "receipt-ad": [
        "размещение оффера на чеках и упаковке",
        "взаимные флаеры на кассе",
        "промокод партнёра на обратной стороне чека",
    ],
}


def upgrade() -> None:
    op.add_column(
        'mechanics',
        sa.Column('offer_examples', JSONB, server_default='[]', nullable=False),
    )
    for slug, examples in OFFER_EXAMPLES.items():
        op.execute(
            sa.text(
                "UPDATE mechanics SET offer_examples = CAST(:examples AS jsonb)"
                " WHERE slug = :slug"
            ).bindparams(
                examples=json.dumps(examples, ensure_ascii=False),
                slug=slug,
            )
        )


def downgrade() -> None:
    op.drop_column('mechanics', 'offer_examples')
