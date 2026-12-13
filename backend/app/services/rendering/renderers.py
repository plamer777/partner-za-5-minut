"""Bundle of the renderers a proposal needs — one wiring point."""

from dataclasses import dataclass

from app.services.rendering.coupon import CouponRenderer
from app.services.rendering.invitation import InvitationRenderer
from app.services.rendering.logo import LogoNormalizer
from app.services.rendering.pitch import PitchRenderer


@dataclass(frozen=True)
class ProposalRenderers:
    """Pitch and PDF renderers grouped for service injection."""

    pitch: PitchRenderer
    coupon: CouponRenderer
    invitation: InvitationRenderer
    logo: LogoNormalizer
