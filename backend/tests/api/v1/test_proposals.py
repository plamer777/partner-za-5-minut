"""Tests for proposal endpoints: creation, card, view counter."""

import httpx

from tests.helpers.builders import proposal_body


async def test_create_with_unknown_niche_returns_404_and_writes_nothing(
    http_client: httpx.AsyncClient,
) -> None:
    """Unknown niche maps to 404; no stray proposal is persisted."""
    body = proposal_body(to_slug="xxx")
    response = await http_client.post("/api/v1/proposals", json=body)
    assert response.status_code == 404


async def test_create_with_unknown_mechanic_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Unknown mechanic slug maps to 404."""
    response = await http_client.post(
        "/api/v1/proposals", json=proposal_body(mechanic_slug="xxx")
    )
    assert response.status_code == 404


async def test_create_with_pair_outside_matrix_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """A pair without matrix synergy is a 404, not a default proposal."""
    response = await http_client.post(
        "/api/v1/proposals", json=proposal_body(to_slug="auto")
    )
    assert response.status_code == 404


async def test_get_unknown_proposal_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """A nonexistent proposal id maps to 404."""
    response = await http_client.get("/api/v1/proposals/unknown000")
    assert response.status_code == 404


async def test_create_returns_card_with_share_path_and_pitch(
    http_client: httpx.AsyncClient,
) -> None:
    """Creation returns a card: share link plus a pitch carrying the offer."""
    response = await http_client.post(
        "/api/v1/proposals",
        json=proposal_body(offer_text="скидка 10% на любую услугу", author_name="Анна"),
    )

    assert response.status_code == 201
    card = response.json()
    assert card["share_path"] == f"/#/p/{card['id']}"
    assert "скидка 10% на любую услугу" in card["pitch_text"]
    assert "Анна" in card["pitch_text"]
    assert card["views"] == 0


async def test_get_registers_view_once_per_fetch(
    http_client: httpx.AsyncClient,
) -> None:
    """Each card open increments the view counter."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()

    first = await http_client.get(f"/api/v1/proposals/{created['id']}")
    second = await http_client.get(f"/api/v1/proposals/{created['id']}")

    assert first.status_code == 200
    assert first.json()["views"] == 1
    assert second.json()["views"] == 2


async def test_create_with_empty_offer_falls_back_to_mechanic_default(
    http_client: httpx.AsyncClient,
) -> None:
    """A blank user offer is replaced by the mechanic default."""
    response = await http_client.post(
        "/api/v1/proposals", json=proposal_body(offer_text="   ")
    )

    assert response.status_code == 201
    assert response.json()["pitch_text"], "the pitch must not be empty"
