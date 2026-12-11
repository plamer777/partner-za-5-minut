"""Persistence repositories, one file per aggregate."""

from app.infrastructure.persistence.repositories.catalog import CatalogRepository
from app.infrastructure.persistence.repositories.colocation import (
    ColocationRepository,
)
from app.infrastructure.persistence.repositories.geo_cache import GeoCacheRepository
from app.infrastructure.persistence.repositories.poi import PoiRepository
from app.infrastructure.persistence.repositories.proposal import ProposalRepository

__all__ = [
    "CatalogRepository",
    "ColocationRepository",
    "GeoCacheRepository",
    "PoiRepository",
    "ProposalRepository",
]
