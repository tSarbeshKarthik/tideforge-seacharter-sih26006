"""Maritime-distance provider boundary."""

from __future__ import annotations

from typing import Protocol

from domain.maritime_routes import MaritimeRouteResult
from domain.maritime_routes import RouteDistanceRequest as RouteDistanceRequest


class MaritimeDistanceProvider(Protocol):
    """Provides validated sailing distance with method and provenance."""

    provider_id: str
    provider_version: str

    def distance(self, request: RouteDistanceRequest) -> MaritimeRouteResult: ...
