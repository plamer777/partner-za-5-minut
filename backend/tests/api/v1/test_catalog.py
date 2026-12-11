"""Tests for catalog endpoints: niches, partner fits, mechanics."""

import httpx


async def test_unknown_niche_partners_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Несуществующая ниша — 404, а не пустой список."""
    response = await http_client.get("/api/v1/niches/xxx/partners")
    assert response.status_code == 404


async def test_mechanics_for_unknown_pair_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Пара ниш вне матрицы синергий — 404."""
    response = await http_client.get(
        "/api/v1/mechanics", params={"from_slug": "dental", "to_slug": "auto"}
    )
    assert response.status_code == 404


async def test_mechanics_for_unknown_niche_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Любой неизвестный slug в паре — 404."""
    response = await http_client.get(
        "/api/v1/mechanics", params={"from_slug": "salon", "to_slug": "xxx"}
    )
    assert response.status_code == 404


async def test_niches_list_is_seeded(http_client: httpx.AsyncClient) -> None:
    """Справочник ниш заполнен сидом и отдаёт карточки."""
    response = await http_client.get("/api/v1/niches")

    assert response.status_code == 200
    niches = response.json()
    assert len(niches) >= 10
    assert {"slug", "name", "emoji", "audience"} <= niches[0].keys()


async def test_partners_sorted_by_score(http_client: httpx.AsyncClient) -> None:
    """Партнёрские ниши уходят по убыванию силы связки."""
    response = await http_client.get("/api/v1/niches/salon/partners")

    assert response.status_code == 200
    partners = response.json()
    assert partners, "у салона красоты должны быть связки"
    scores = [p["score"] for p in partners]
    assert scores == sorted(scores, reverse=True)
    assert partners[0]["why"], "обоснование связки обязательно"


async def test_mechanics_for_known_pair(http_client: httpx.AsyncClient) -> None:
    """Известная пара отдаёт рекомендованные механики с оффером."""
    response = await http_client.get(
        "/api/v1/mechanics", params={"from_slug": "salon", "to_slug": "coffee"}
    )

    assert response.status_code == 200
    mechanics = response.json()
    assert mechanics
    assert all(m["default_offer"] for m in mechanics)
