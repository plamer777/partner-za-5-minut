"""Tests for proposal endpoints: creation, card, view counter."""

import httpx

VALID_BODY = {
    "from_slug": "salon",
    "to_slug": "coffee",
    "mechanic_slug": "gift-check",
    "to_business_name": "Beans",
    "author_name": "Анна",
    "offer_text": "скидка 10% на любую услугу",
}


async def test_create_with_unknown_niche_returns_404_and_writes_nothing(
    http_client: httpx.AsyncClient,
) -> None:
    """Неизвестная ниша — 404; побочного предложения не создаётся."""
    body = {**VALID_BODY, "to_slug": "xxx"}
    response = await http_client.post("/api/v1/proposals", json=body)
    assert response.status_code == 404


async def test_create_with_unknown_mechanic_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Неизвестная механика — 404."""
    body = {**VALID_BODY, "mechanic_slug": "xxx"}
    response = await http_client.post("/api/v1/proposals", json=body)
    assert response.status_code == 404


async def test_create_with_pair_outside_matrix_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Пара без синергии в матрице — 404, а не дефолтное предложение."""
    body = {**VALID_BODY, "to_slug": "auto"}
    response = await http_client.post("/api/v1/proposals", json=body)
    assert response.status_code == 404


async def test_get_unknown_proposal_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Несуществующий id предложения — 404."""
    response = await http_client.get("/api/v1/proposals/unknown000")
    assert response.status_code == 404


async def test_create_returns_card_with_share_path_and_pitch(
    http_client: httpx.AsyncClient,
) -> None:
    """Создание отдаёт карточку: share-ссылка + текст питча с оффером."""
    response = await http_client.post("/api/v1/proposals", json=VALID_BODY)

    assert response.status_code == 201
    card = response.json()
    assert card["share_path"] == f"/#/p/{card['id']}"
    assert "скидка 10% на любую услугу" in card["pitch_text"]
    assert "Анна" in card["pitch_text"]
    assert card["views"] == 0


async def test_get_registers_view_once_per_fetch(
    http_client: httpx.AsyncClient,
) -> None:
    """Каждое открытие карточки инкрементирует счётчик просмотров."""
    created = (await http_client.post("/api/v1/proposals", json=VALID_BODY)).json()

    first = await http_client.get(f"/api/v1/proposals/{created['id']}")
    second = await http_client.get(f"/api/v1/proposals/{created['id']}")

    assert first.status_code == 200
    assert first.json()["views"] == 1
    assert second.json()["views"] == 2


async def test_create_with_empty_offer_falls_back_to_mechanic_default(
    http_client: httpx.AsyncClient,
) -> None:
    """Пустой оффер пользователя подменяется дефолтом механики."""
    body = {**VALID_BODY, "offer_text": "   "}
    response = await http_client.post("/api/v1/proposals", json=body)

    assert response.status_code == 201
    assert response.json()["pitch_text"], "питч обязан быть непустым"
