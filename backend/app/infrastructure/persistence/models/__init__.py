"""ORM models, one entity per file; re-exported for stable import paths."""

from app.infrastructure.persistence.models.base import utcnow
from app.infrastructure.persistence.models.colocation import NicheColocation
from app.infrastructure.persistence.models.mechanic import FitMechanic, Mechanic
from app.infrastructure.persistence.models.niche import Niche
from app.infrastructure.persistence.models.partner_fit import PartnerFit
from app.infrastructure.persistence.models.poi import NichePoi
from app.infrastructure.persistence.models.proposal import Proposal
from app.infrastructure.persistence.models.telegram_subscription import (
    TelegramSubscription,
)

__all__ = [
    "FitMechanic",
    "Mechanic",
    "Niche",
    "NicheColocation",
    "NichePoi",
    "PartnerFit",
    "Proposal",
    "TelegramSubscription",
    "utcnow",
]
