"""Contracts for reproducible analytical maritime-route calculations.

Open-source graph routes are procurement-model inputs, never navigational
routes or passage plans.  Endpoint reference points retain their own source
provenance independently from the derived route.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.provenance import Provenance
from domain.terminal_reference import GeographicReferencePoint
from domain.voyage_economics import (
    AssumptionClass,
    DistanceBasis,
    EconomicsAssumption,
    SeaDistance,
)

NAVIGATIONAL_DISCLAIMER = (
    "TideForge route distances generated from the open-source routing graph are "
    "analytical approximations for procurement/voyage-economics modelling and are "
    "not certified navigational routes or passage plans."
)


class StrictRouteModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class RouteResolutionStatus(StrEnum):
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"


class RouteFailureCode(StrEnum):
    MISSING_ENDPOINT_COORDINATE = "MISSING_ENDPOINT_COORDINATE"
    SAME_ENDPOINT = "SAME_ENDPOINT"
    ENDPOINT_CANNOT_BE_SNAPPED = "ENDPOINT_CANNOT_BE_SNAPPED"
    ROUTE_UNAVAILABLE = "ROUTE_UNAVAILABLE"
    PROVIDER_FAILURE = "PROVIDER_FAILURE"
    UNSUPPORTED_RESTRICTION = "UNSUPPORTED_RESTRICTION"
    CORRUPTED_NETWORK = "CORRUPTED_NETWORK"
    MISSING_PROVIDER_DEPENDENCY = "MISSING_PROVIDER_DEPENDENCY"
    PROVIDER_VERSION_MISMATCH = "PROVIDER_VERSION_MISMATCH"
    SANITY_CHECK_FAILED = "SANITY_CHECK_FAILED"


class CoordinateQuality(StrEnum):
    AUTHORITATIVE_PORT_REFERENCE = "AUTHORITATIVE_PORT_REFERENCE"
    AUTHORITATIVE_TERMINAL_REFERENCE = "AUTHORITATIVE_TERMINAL_REFERENCE"
    AUTHORITATIVE_PILOT_BOARDING_REFERENCE = (
        "AUTHORITATIVE_PILOT_BOARDING_REFERENCE"
    )
    AUTHORITATIVE_PORT_LEVEL_MARITIME_REFERENCE = (
        "AUTHORITATIVE_PORT_LEVEL_MARITIME_REFERENCE"
    )
    OTHER_APPROXIMATION = "OTHER_APPROXIMATION"


class RouteCoordinate(StrictRouteModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class RouteEndpointReference(StrictRouteModel):
    location_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    name: str = Field(min_length=1)
    port_id: str | None = None
    terminal_id: str | None = None
    coordinate_quality: CoordinateQuality
    reference_point: GeographicReferencePoint | None
    notes: str | None = None


class RouteEndpointRegistry(StrictRouteModel):
    schema_version: Literal["1.0"] = "1.0"
    endpoints: tuple[RouteEndpointReference, ...]

    @model_validator(mode="after")
    def validate_unique_endpoints(self) -> RouteEndpointRegistry:
        identifiers = [item.location_id for item in self.endpoints]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Route endpoint identifiers must be unique.")
        return self

    def endpoint(self, location_id: str) -> RouteEndpointReference | None:
        return next((item for item in self.endpoints if item.location_id == location_id), None)


class MaritimeRoutingOptions(StrictRouteModel):
    algorithm: Literal["dijkstra"] = "dijkstra"
    snap_warning_threshold_nm: Decimal = Field(default=Decimal("25"), ge=0, le=500)
    route_ratio_review_threshold: Decimal = Field(default=Decimal("2"), gt=1, le=10)
    excluded_passages: tuple[str, ...] = ()

    @model_validator(mode="after")
    def reject_unsupported_restrictions(self) -> MaritimeRoutingOptions:
        if self.excluded_passages:
            raise ValueError(
                "SCGraph Marnet passage restrictions are unsupported in Phase D2; "
                "no restriction was applied."
            )
        return self


class RouteDistanceRequest(StrictRouteModel):
    route_id: str = Field(min_length=1)
    origin_location_id: str = Field(min_length=1)
    destination_location_id: str = Field(min_length=1)
    options: MaritimeRoutingOptions = Field(default_factory=MaritimeRoutingOptions)


class EndpointSnap(StrictRouteModel):
    requested_coordinate: RouteCoordinate
    snapped_coordinate: RouteCoordinate
    snap_distance_nm: Decimal = Field(ge=0)
    warning_threshold_nm: Decimal = Field(ge=0)
    exceeds_warning_threshold: bool


class RouteEndpointResult(StrictRouteModel):
    reference: RouteEndpointReference
    snap: EndpointSnap | None = None


class GeoJsonLineString(StrictRouteModel):
    type: Literal["LineString"] = "LineString"
    coordinates: tuple[tuple[float, float], ...] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_coordinate_ranges(self) -> GeoJsonLineString:
        invalid = any(
            not (-180 <= longitude <= 180 and -90 <= latitude <= 90)
            for longitude, latitude in self.coordinates
        )
        if invalid:
            raise ValueError("GeoJSON route coordinates must be valid longitude/latitude pairs.")
        return self


class DistanceConversion(StrictRouteModel):
    provider_value: Decimal = Field(gt=0)
    provider_unit: Literal["km"] = "km"
    nautical_miles: Decimal = Field(gt=0)
    method: Literal["kilometres / 1.852"] = "kilometres / 1.852"
    standard: Literal["SI nautical mile = exactly 1852 metres"] = (
        "SI nautical mile = exactly 1852 metres"
    )


class RouteSanityChecks(StrictRouteModel):
    geodesic_lower_bound_nm: Decimal = Field(gt=0)
    maritime_to_geodesic_ratio: Decimal = Field(ge=1)
    geodesic_lower_bound_passed: Literal[True] = True
    geometry_valid: Literal[True] = True
    antimeridian_crossing: bool


class RouteCalculationFingerprint(StrictRouteModel):
    provider_id: str
    provider_version: str
    network_version: str
    origin: RouteCoordinate
    destination: RouteCoordinate
    routing_options: MaritimeRoutingOptions
    result_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class RouteArtifactLineage(StrictRouteModel):
    artifact_version: str = Field(min_length=1)
    supersedes_artifact: str = Field(min_length=1)
    supersedes_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    change_reason: str = Field(min_length=1)


class MaritimeRouteResult(StrictRouteModel):
    schema_version: Literal["1.0"] = "1.0"
    route_id: str
    label: Literal["Open-source maritime-route approximation"] = (
        "Open-source maritime-route approximation"
    )
    status: RouteResolutionStatus
    failure_code: RouteFailureCode | None = None
    provider_id: str
    provider_version: str
    network_id: str
    network_version: str
    network_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    origin: RouteEndpointResult
    destination: RouteEndpointResult
    geometry: GeoJsonLineString | None = None
    distance: DistanceConversion | None = None
    calculated_at: datetime
    route_classification: Literal[DistanceBasis.MARITIME_ROUTE_APPROXIMATION] = (
        DistanceBasis.MARITIME_ROUTE_APPROXIMATION
    )
    fingerprint: RouteCalculationFingerprint | None = None
    lineage: RouteArtifactLineage | None = None
    sanity_checks: RouteSanityChecks | None = None
    provenance: Provenance
    warnings: tuple[str, ...]
    navigational_disclaimer: str = NAVIGATIONAL_DISCLAIMER

    @model_validator(mode="after")
    def validate_resolution_shape(self) -> MaritimeRouteResult:
        resolved_fields = (self.geometry, self.distance, self.fingerprint, self.sanity_checks)
        if self.status == RouteResolutionStatus.RESOLVED:
            if self.failure_code is not None or any(item is None for item in resolved_fields):
                raise ValueError(
                    "A resolved route requires all calculation fields and no failure code."
                )
            if self.origin.snap is None or self.destination.snap is None:
                raise ValueError("A resolved route requires endpoint snap metadata.")
        elif self.failure_code is None or any(item is not None for item in resolved_fields):
            raise ValueError(
                "An unresolved route requires a failure code and no calculated result fields."
            )
        if self.navigational_disclaimer != NAVIGATIONAL_DISCLAIMER:
            raise ValueError("The permanent non-navigational disclaimer cannot be changed.")
        return self

    def as_sea_distance(self) -> SeaDistance:
        """Adapt a resolved route to the existing voyage-economics boundary."""
        if self.status != RouteResolutionStatus.RESOLVED or self.distance is None:
            raise ValueError("An unresolved maritime route cannot drive voyage economics.")
        if self.fingerprint is None:
            raise ValueError("A resolved maritime route must retain its fingerprint.")
        return SeaDistance(
            nautical_miles=self.distance.nautical_miles,
            basis=DistanceBasis.MARITIME_ROUTE_APPROXIMATION,
            input_reference=f"MARITIME-ROUTE-{self.fingerprint.fingerprint.upper()}",
            provenance=self.provenance,
        )

    def as_economics_assumption(self) -> EconomicsAssumption:
        """Create the matching assumption-ledger entry required by economics."""
        if self.status != RouteResolutionStatus.RESOLVED or self.fingerprint is None:
            raise ValueError("An unresolved maritime route has no economics assumption.")
        reference = f"MARITIME-ROUTE-{self.fingerprint.fingerprint.upper()}"
        return EconomicsAssumption(
            assumption_id=reference,
            label="Open-source maritime-route approximation",
            classification=AssumptionClass.MODEL_ESTIMATED,
            value_description=(
                f"SCGraph {self.provider_version} / {self.network_version} analytical route"
            ),
            provenance=self.provenance,
            notes=self.navigational_disclaimer,
        )


class RouteValidationStatus(StrEnum):
    WITHIN_TOLERANCE = "WITHIN_TOLERANCE"
    OUTSIDE_TOLERANCE = "OUTSIDE_TOLERANCE"
    UNRESOLVED = "UNRESOLVED"


class RouteDistanceValidation(StrictRouteModel):
    primary_distance_nm: Decimal = Field(gt=0)
    reference_distance_nm: Decimal | None = Field(default=None, gt=0)
    absolute_difference_nm: Decimal | None = Field(default=None, ge=0)
    percentage_difference: Decimal | None = Field(default=None, ge=0)
    reference_source: Provenance | None = None
    status: RouteValidationStatus

    @model_validator(mode="after")
    def validate_reference_shape(self) -> RouteDistanceValidation:
        comparison = (
            self.reference_distance_nm,
            self.absolute_difference_nm,
            self.percentage_difference,
            self.reference_source,
        )
        if self.status == RouteValidationStatus.UNRESOLVED:
            if any(item is not None for item in comparison):
                raise ValueError("Unresolved validation must not contain a fabricated reference.")
        elif any(item is None for item in comparison):
            raise ValueError("Resolved validation requires distance, differences, and source.")
        return self
