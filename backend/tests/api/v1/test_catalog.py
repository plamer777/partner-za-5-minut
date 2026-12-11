"""Tests for catalog endpoints: niches, partner fits, mechanics."""

import httpx
from app.infrastructure.persistence.repositories import ColocationRepository
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession


async def test_unknown_niche_partners_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """An unknown niche is a 404, not an empty list."""
    response = await http_client.get("/api/v1/niches/xxx/partners")
    assert response.status_code == 404


async def test_mechanics_for_unknown_pair_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """A niche pair outside the synergy matrix is a 404."""
    response = await http_client.get(
        "/api/v1/mechanics", params={"from_slug": "dental", "to_slug": "auto"}
    )
    assert response.status_code == 404


async def test_mechanics_for_unknown_niche_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Any unknown slug in the pair is a 404."""
    response = await http_client.get(
        "/api/v1/mechanics", params={"from_slug": "salon", "to_slug": "xxx"}
    )
    assert response.status_code == 404


async def test_niches_list_is_seeded(http_client: httpx.AsyncClient) -> None:
    """The niche catalog is seeded and returns cards."""
    response = await http_client.get("/api/v1/niches")

    assert response.status_code == 200
    niches = response.json()
    assert len(niches) >= 10
    assert {"slug", "name", "emoji", "audience"} <= niches[0].keys()


async def test_partners_sorted_by_score(http_client: httpx.AsyncClient) -> None:
    """Partner niches come sorted by descending fit score."""
    response = await http_client.get("/api/v1/niches/salon/partners")

    assert response.status_code == 200
    partners = response.json()
    assert partners, "a beauty salon must have partner fits"
    scores = [p["score"] for p in partners]
    assert scores == sorted(scores, reverse=True)
    assert partners[0]["why"], "the fit rationale is required"


async def test_partners_prefer_measured_score(
    http_client: httpx.AsyncClient, test_engine: AsyncEngine
) -> None:
    """A measured adjacency overrides the curated fit score."""
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        # Curated score for salon->coffee is 90; measured says 33.
        await ColocationRepository(session).upsert("salon", "coffee", "msk", 100, 33)

    response = await http_client.get("/api/v1/niches/salon/partners")

    assert response.status_code == 200
    partners = {p["slug"]: p for p in response.json()}
    assert partners["coffee"]["score"] == 33
    assert partners["coffee"]["measured_pct"] == 33
    assert partners["coffee"]["measured_total"] == 100
    assert partners["flowers"]["measured_pct"] is None


async def test_mechanics_for_known_pair(http_client: httpx.AsyncClient) -> None:
    """A known pair returns recommended mechanics with offers."""
    response = await http_client.get(
        "/api/v1/mechanics", params={"from_slug": "salon", "to_slug": "coffee"}
    )

    assert response.status_code == 200
    mechanics = response.json()
    assert mechanics
    assert all(m["default_offer"] for m in mechanics)
