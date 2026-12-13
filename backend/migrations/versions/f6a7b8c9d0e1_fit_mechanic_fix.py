"""fit mechanic logic fix + welcome-pack wording

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-15 23:20:00.000000

Welcome-pack only makes sense where the partner actually hands welcome
packs to new clients (centres, salons, clinics) — not at coffee shops,
restaurants or florists. Bundle needs two combinable services — a retail
partner cannot join a service kit. Re-seat those fit_mechanics rows and
refresh the welcome-pack offer wording.
"""
import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'f6a7b8c9d0e1'
down_revision: str | None = 'e5f6a7b8c9d0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (from_slug, to_slug) -> ordered mechanic slugs; matches catalog.json.
FIT_FIX = {
    ("salon", "flowers"): ["gift-cert", "gift-check"],
    ("barbershop", "clothes"): ["cross-coupons", "ref-bonus"],
    ("spa", "flowers"): ["gift-cert", "gift-check"],
    ("kids", "coffee"): ["gift-check", "joint-event"],
    ("kids", "cafe"): ["gift-check", "cross-coupons"],
    ("pet", "coffee"): ["joint-event", "cross-coupons"],
}

# Mechanics' shared pitch templates from catalog.json.
PITCH = {
    "gift-check": "Здравствуйте! Я {author}, у меня {from_niche} рядом с вами. Предлагаю взаимный обмен: я дарю вашим клиентам {offer} вместе с чеком, вы — моим клиентам ваш бонус. Оба бизнеса получают новых гостей без рекламного бюджета. Удобно созвониться на 10 минут?",
    "cross-coupons": "Здравствуйте! Я {author}, {from_niche} неподалёку. Идея на 10 минут: кладём друг у друга на кассе купоны со скидкой — {offer}. Ваши гости приходят ко мне, мои — к вам. Покажу макет купона, если интересно?",
    "ref-bonus": "Здравствуйте! Я {author}, {from_niche} по соседству. Предлагаю персональный промокод для ваших клиентов — {offer}. Вы получаете благодарных клиентов и обратный бонус, я — новых гостей. Обсудим?",
    "joint-event": "Здравствуйте! Я {author}, {from_niche} рядом с вами. А если провести совместный вечер для наших клиентов? {offer}. Делим расходы пополам, клиентов — у каждого свои. Когда удобно обсудить?",
}

WELCOME_PACK_EXAMPLES = [
    "мини-подарок или скидка 15% в welcome-пакете",
    "пробник продукта в welcome-наборе нового клиента",
    "промокод на первую услугу в пакете приветствия",
]


def upgrade() -> None:
    conn = op.get_bind()

    conn.execute(
        sa.text("UPDATE mechanics SET offer_examples = CAST(:examples AS jsonb)"
                " WHERE slug = 'welcome-pack'").bindparams(
            examples=json.dumps(WELCOME_PACK_EXAMPLES, ensure_ascii=False)
        )
    )

    fit_ids = sa.text(
        "SELECT pf.id FROM partner_fits pf"
        " JOIN niches f ON f.id = pf.from_niche_id"
        " JOIN niches t ON t.id = pf.to_niche_id"
        " WHERE f.slug = :f AND t.slug = :t"
    )
    mech_id = sa.text("SELECT id FROM mechanics WHERE slug = :slug")
    for (from_slug, to_slug), new_mechs in FIT_FIX.items():
        # Fresh databases migrate empty tables before seeding — catalog.json
        # already carries the corrected rows, so absent fits need no update.
        fit_id = conn.execute(
            fit_ids, {"f": from_slug, "t": to_slug}
        ).scalar()
        if fit_id is None:
            continue

        # Replaced mechanics lose their rows; surviving ones keep position.
        conn.execute(
            sa.text(
                "DELETE FROM fit_mechanics WHERE partner_fit_id = :fid"
                " AND mechanic_id NOT IN (SELECT id FROM mechanics"
                "                       WHERE slug = ANY(:slugs))"
            ).bindparams(fid=fit_id, slugs=new_mechs)
        )
        for slug in new_mechs:
            mid = conn.execute(mech_id, {"slug": slug}).scalar()
            if mid is None:
                continue
            exists = conn.execute(
                sa.text(
                    "SELECT 1 FROM fit_mechanics"
                    " WHERE partner_fit_id = :fid AND mechanic_id = :mid"
                ),
                {"fid": fit_id, "mid": mid},
            ).scalar()
            if exists is None:
                conn.execute(
                    sa.text(
                        "INSERT INTO fit_mechanics"
                        " (partner_fit_id, mechanic_id, pitch_template)"
                        " VALUES (:fid, :mid, :pitch)"
                    ).bindparams(fid=fit_id, mid=mid, pitch=PITCH[slug])
                )


def downgrade() -> None:
    pass
