"""Maritime-distance provider boundary; no routing provider is installed in D1."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from domain.voyage_economics import SeaDistance


class RouteDistanceRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    route_id: str = Field(min_length=1)
    origin_location_id: str = Field(min_length=1)
    destination_location_id: str = Field(min_length=1)


class MaritimeDistanceProvider(Protocol):
    """Provides validated sailing distance with method and provenance."""

    provider_id: str
    provider_version: str

    def distance(self, request: RouteDistanceRequest) -> SeaDistance: ...
