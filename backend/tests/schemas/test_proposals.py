"""ProposalCreate input normalization: case rules per audience."""

from app.schemas.proposals import ProposalCreate

from tests.helpers.builders import proposal_body


def test_offer_text_starts_lowercase() -> None:
    """The partner-facing offer joins the pitch mid-sentence."""
    body = ProposalCreate(
        **proposal_body(offer_text="Роза в подарок новым клиентам салона")
    )
    assert body.offer_text == "роза в подарок новым клиентам салона"


def test_offer_text_keeps_inner_capitals() -> None:
    """Only the leading letter lowers — brand names stay intact."""
    body = ProposalCreate(
        **proposal_body(offer_text="Скидка на окна Rehau для VIP")
    )
    assert body.offer_text == "скидка на окна Rehau для VIP"


def test_coupon_text_starts_capitalized() -> None:
    """The client-facing coupon reads as a standalone phrase."""
    body = ProposalCreate(**proposal_body(coupon_text="роза в подарок"))
    assert body.coupon_text == "Роза в подарок"


def test_coupon_text_none_stays_none() -> None:
    """An absent coupon text is not invented."""
    assert ProposalCreate(**proposal_body()).coupon_text is None


def test_empty_offer_stays_empty() -> None:
    """An empty offer does not break the slicer."""
    assert ProposalCreate(**proposal_body(offer_text="")).offer_text == ""
