"""Checksum-pinned, offline SCGraph maritime-distance provider.

The runtime never asks SCGraph to download a graph.  Provisioning is an
explicit developer/deployment action; calculations load a verified local copy
of the graph tied to the SCGraph 3.4.1 source tag.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import json
import os
import ssl
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Protocol, cast
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import certifi
from pydantic import ValidationError

from domain.enums import ProvenanceQuality
from domain.maritime_routes import (
    NAVIGATIONAL_DISCLAIMER,
    DistanceConversion,
    EndpointSnap,
    GeoJsonLineString,
    MaritimeRouteResult,
    RouteCalculationFingerprint,
    RouteCoordinate,
    RouteDistanceRequest,
    RouteEndpointReference,
    RouteEndpointRegistry,
    RouteEndpointResult,
    RouteFailureCode,
    RouteResolutionStatus,
    RouteSanityChecks,
)
from domain.provenance import Provenance

SCGRAPH_PROVIDER_ID = "SCGraph"
SCGRAPH_VERSION = "3.4.1"
MARNET_NETWORK_ID = "marnet"
MARNET_SOURCE_COMMIT = "04a46a3161d0c5cb57164a844c06df0589e11d5d"
MARNET_SHA256 = "de1ee5c22a19e248219c6eb83a50e61709cdebb56f7cd7067ac368a89f61d515"
MARNET_NETWORK_VERSION = f"scgraph-3.4.1@{MARNET_SOURCE_COMMIT}"
MARNET_SOURCE_URL = (
    "https://raw.githubusercontent.com/connor-makowski/scgraph/"
    f"{MARNET_SOURCE_COMMIT}/geographs/marnet.graphjson"
)
ENDPOINT_REGISTRY_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "reference"
    / "routes"
    / "maritime-endpoints.json"
)
KILOMETRES_PER_NAUTICAL_MILE = Decimal("1.852")
LOWER_BOUND_TOLERANCE_NM = Decimal("0.1")
_EARTH_RADIUS_KM = 6371.0088
_PROVISIONING_HOSTS = frozenset({"raw.githubusercontent.com"})


class _GeoGraph(Protocol):
    def get_shortest_path(
        self,
        *,
        origin_node: dict[str, float],
        destination_node: dict[str, float],
        output_units: str,
        algorithm_fn: str,
        off_graph_circuity: int,
        node_addition_type: str,
        destination_node_addition_type: str,
        silent: bool,
    ) -> dict[str, object]: ...


class _GeoGraphType(Protocol):
    def load_from_graphjson(self, filename: str) -> _GeoGraph: ...


class RouteReferenceError(RuntimeError):
    """Installed endpoint references are unavailable or invalid."""


class RouteEndpointNotFoundError(RouteReferenceError):
    """A caller selected an endpoint absent from the installed registry."""


def default_network_path() -> Path:
    """Return the deterministic per-user cache path without creating it."""
    local_data = os.environ.get("LOCALAPPDATA")
    cache_root = Path(local_data) if local_data else Path(tempfile.gettempdir())
    return cache_root / "TideForge" / "maritime-routing" / "marnet-3.4.1.graphjson"


def load_route_endpoint_registry(
    path: Path = ENDPOINT_REGISTRY_PATH,
) -> RouteEndpointRegistry:
    try:
        return RouteEndpointRegistry.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as exc:
        raise RouteReferenceError(f"Invalid maritime endpoint registry at {path}.") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def provision_marnet_network(destination: Path | None = None) -> Path:
    """Download the immutable graph once, verify it, then install atomically."""
    target = destination or default_network_path()
    parsed = urlparse(MARNET_SOURCE_URL)
    if parsed.scheme != "https" or parsed.hostname not in _PROVISIONING_HOSTS:
        raise RouteReferenceError("The configured maritime-network source is not allow-listed.")
    target.parent.mkdir(parents=True, exist_ok=True)
    request = Request(  # noqa: S310 - URL is an immutable, allow-listed HTTPS constant.
        MARNET_SOURCE_URL,
        headers={"User-Agent": "TideForge/0.1 maritime-network-provisioner"},
    )
    context = ssl.create_default_context(cafile=certifi.where())
    temporary_path: Path | None = None
    try:
        with urlopen(request, timeout=60, context=context) as response:  # noqa: S310
            if response.geturl() != MARNET_SOURCE_URL:
                raise RouteReferenceError("Unexpected redirect while provisioning Marnet.")
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                while block := response.read(1024 * 1024):
                    temporary.write(block)
        if temporary_path is None or _sha256(temporary_path) != MARNET_SHA256:
            raise RouteReferenceError("Downloaded Marnet graph failed its SHA-256 integrity check.")
        os.replace(temporary_path, target)
        temporary_path = None
        return target
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _coordinate(point: object) -> RouteCoordinate:
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("SCGraph returned a malformed coordinate.")
    latitude, longitude = point
    if not isinstance(latitude, (int, float)) or not isinstance(longitude, (int, float)):
        raise ValueError("SCGraph returned a non-numeric coordinate.")
    return RouteCoordinate(latitude=float(latitude), longitude=float(longitude))


def _haversine_nm(origin: RouteCoordinate, destination: RouteCoordinate) -> Decimal:
    from math import asin, cos, radians, sin, sqrt

    origin_latitude = radians(origin.latitude)
    destination_latitude = radians(destination.latitude)
    latitude_delta = radians(destination.latitude - origin.latitude)
    longitude_delta = radians(destination.longitude - origin.longitude)
    chord = sin(latitude_delta / 2) ** 2 + (
        cos(origin_latitude)
        * cos(destination_latitude)
        * sin(longitude_delta / 2) ** 2
    )
    kilometres = _EARTH_RADIUS_KM * 2 * asin(sqrt(chord))
    return Decimal(str(kilometres)) / KILOMETRES_PER_NAUTICAL_MILE


def _canonical_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _provider_provenance(
    calculated_at: datetime, *, network_version: str, network_sha256: str
) -> Provenance:
    return Provenance(
        source_name="SCGraph 3.4.1 with Marnet maritime network",
        source_url="https://github.com/connor-makowski/scgraph/tree/3.4.1",
        publisher="SCGraph open-source project",
        retrieved_at=calculated_at,
        license_class="MIT; Marnet-derived source attribution: searoute-py Apache-2.0",
        quality_class=ProvenanceQuality.PUBLIC_THIRD_PARTY,
        is_synthetic=False,
        notes=(
            f"Derived analytical route using network {network_version}, "
            f"SHA-256 {network_sha256}. {NAVIGATIONAL_DISCLAIMER}"
        ),
    )


class ScgraphMaritimeDistanceProvider:
    """Pure-Python SCGraph provider over a local checksum-verified Marnet graph."""

    provider_id = SCGRAPH_PROVIDER_ID
    provider_version = SCGRAPH_VERSION
    network_id = MARNET_NETWORK_ID
    network_version = MARNET_NETWORK_VERSION

    def __init__(
        self,
        *,
        network_path: Path | None = None,
        network_sha256: str = MARNET_SHA256,
        network_version: str = MARNET_NETWORK_VERSION,
        endpoints: RouteEndpointRegistry | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._network_path = network_path or default_network_path()
        self._network_sha256 = network_sha256
        self.network_version = network_version
        self._endpoints = endpoints or load_route_endpoint_registry()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._graph: _GeoGraph | None = None

    def _unresolved(
        self,
        *,
        request: RouteDistanceRequest,
        origin: RouteEndpointReference,
        destination: RouteEndpointReference,
        failure_code: RouteFailureCode,
        warning: str,
        calculated_at: datetime,
    ) -> MaritimeRouteResult:
        return MaritimeRouteResult(
            route_id=request.route_id,
            status=RouteResolutionStatus.UNRESOLVED,
            failure_code=failure_code,
            provider_id=self.provider_id,
            provider_version=self.provider_version,
            network_id=self.network_id,
            network_version=self.network_version,
            network_sha256=self._network_sha256,
            origin=RouteEndpointResult(reference=origin),
            destination=RouteEndpointResult(reference=destination),
            calculated_at=calculated_at,
            provenance=_provider_provenance(
                calculated_at,
                network_version=self.network_version,
                network_sha256=self._network_sha256,
            ),
            warnings=(warning, NAVIGATIONAL_DISCLAIMER),
        )

    def _load_graph(self) -> tuple[_GeoGraph | None, RouteFailureCode | None, str | None]:
        if self._graph is not None:
            return self._graph, None, None
        if not self._network_path.exists():
            return (
                None,
                RouteFailureCode.ROUTE_UNAVAILABLE,
                "The checksum-pinned local Marnet graph is not provisioned; "
                "no network fallback was attempted.",
            )
        if _sha256(self._network_path) != self._network_sha256:
            return (
                None,
                RouteFailureCode.CORRUPTED_NETWORK,
                "The local Marnet graph checksum is invalid.",
            )
        try:
            installed_version = importlib.metadata.version("scgraph")
            if installed_version != self.provider_version:
                return (
                    None,
                    RouteFailureCode.PROVIDER_VERSION_MISMATCH,
                    f"SCGraph {self.provider_version} is required; found {installed_version}.",
                )
            module = importlib.import_module("scgraph")
        except (ImportError, importlib.metadata.PackageNotFoundError):
            return (
                None,
                RouteFailureCode.MISSING_PROVIDER_DEPENDENCY,
                "SCGraph 3.4.1 is not installed; no geodesic fallback was attempted.",
            )
        try:
            geograph_type = cast(_GeoGraphType, module.GeoGraph)
            self._graph = geograph_type.load_from_graphjson(str(self._network_path))
        except Exception:
            return (
                None,
                RouteFailureCode.PROVIDER_FAILURE,
                "SCGraph could not load the verified graph.",
            )
        return self._graph, None, None

    def distance(self, request: RouteDistanceRequest) -> MaritimeRouteResult:
        """Calculate one analytical route without any network access or fallback."""
        calculated_at = self._clock().astimezone(UTC)
        origin = self._endpoints.endpoint(request.origin_location_id)
        destination = self._endpoints.endpoint(request.destination_location_id)
        if origin is None:
            raise RouteEndpointNotFoundError(
                f"Unknown maritime origin reference: {request.origin_location_id}"
            )
        if destination is None:
            raise RouteEndpointNotFoundError(
                f"Unknown maritime destination reference: {request.destination_location_id}"
            )
        if origin.reference_point is None or destination.reference_point is None:
            return self._unresolved(
                request=request,
                origin=origin,
                destination=destination,
                failure_code=RouteFailureCode.MISSING_ENDPOINT_COORDINATE,
                warning="An endpoint lacks a provenance-backed maritime reference coordinate.",
                calculated_at=calculated_at,
            )
        requested_origin = RouteCoordinate(
            latitude=origin.reference_point.latitude,
            longitude=origin.reference_point.longitude,
        )
        requested_destination = RouteCoordinate(
            latitude=destination.reference_point.latitude,
            longitude=destination.reference_point.longitude,
        )
        if request.origin_location_id == request.destination_location_id or (
            requested_origin == requested_destination
        ):
            return self._unresolved(
                request=request,
                origin=origin,
                destination=destination,
                failure_code=RouteFailureCode.SAME_ENDPOINT,
                warning="Origin and destination are identical; no positive maritime route exists.",
                calculated_at=calculated_at,
            )
        graph, failure_code, warning = self._load_graph()
        if graph is None or failure_code is not None or warning is not None:
            return self._unresolved(
                request=request,
                origin=origin,
                destination=destination,
                failure_code=failure_code or RouteFailureCode.PROVIDER_FAILURE,
                warning=warning or "The maritime provider failed without a route.",
                calculated_at=calculated_at,
            )
        try:
            raw = graph.get_shortest_path(
                origin_node=requested_origin.model_dump(),
                destination_node=requested_destination.model_dump(),
                output_units="km",
                algorithm_fn=request.options.algorithm,
                off_graph_circuity=1,
                node_addition_type="kdclosest",
                destination_node_addition_type="kdclosest",
                silent=True,
            )
        except Exception:
            return self._unresolved(
                request=request,
                origin=origin,
                destination=destination,
                failure_code=RouteFailureCode.PROVIDER_FAILURE,
                warning="SCGraph failed while calculating the route.",
                calculated_at=calculated_at,
            )
        provider_length = raw.get("length")
        raw_path = raw.get("coordinate_path")
        if not isinstance(provider_length, (int, float)) or provider_length <= 0:
            return self._unresolved(
                request=request,
                origin=origin,
                destination=destination,
                failure_code=RouteFailureCode.ROUTE_UNAVAILABLE,
                warning=(
                    "SCGraph returned no positive route; no geodesic fallback was attempted."
                ),
                calculated_at=calculated_at,
            )
        if not isinstance(raw_path, list) or len(raw_path) < 4:
            return self._unresolved(
                request=request,
                origin=origin,
                destination=destination,
                failure_code=RouteFailureCode.ENDPOINT_CANNOT_BE_SNAPPED,
                warning=(
                    "SCGraph returned no usable endpoint snaps; no geodesic fallback "
                    "was attempted."
                ),
                calculated_at=calculated_at,
            )
        try:
            latitude_longitude_path = tuple(_coordinate(point) for point in raw_path)
            snapped_origin = latitude_longitude_path[1]
            snapped_destination = latitude_longitude_path[-2]
            geometry = GeoJsonLineString(
                coordinates=tuple(
                    (point.longitude, point.latitude) for point in latitude_longitude_path
                )
            )
        except Exception:
            return self._unresolved(
                request=request,
                origin=origin,
                destination=destination,
                failure_code=RouteFailureCode.PROVIDER_FAILURE,
                warning=(
                    "SCGraph returned malformed route geometry; no geodesic fallback was "
                    "attempted."
                ),
                calculated_at=calculated_at,
            )

        provider_km = Decimal(str(provider_length))
        nautical_miles = provider_km / KILOMETRES_PER_NAUTICAL_MILE
        geodesic_nm = _haversine_nm(requested_origin, requested_destination)
        if nautical_miles + LOWER_BOUND_TOLERANCE_NM < geodesic_nm:
            return self._unresolved(
                request=request,
                origin=origin,
                destination=destination,
                failure_code=RouteFailureCode.SANITY_CHECK_FAILED,
                warning="The maritime route failed its independent geodesic lower-bound check.",
                calculated_at=calculated_at,
            )
        origin_snap_nm = _haversine_nm(requested_origin, snapped_origin)
        destination_snap_nm = _haversine_nm(snapped_destination, requested_destination)
        threshold = request.options.snap_warning_threshold_nm
        origin_snap = EndpointSnap(
            requested_coordinate=requested_origin,
            snapped_coordinate=snapped_origin,
            snap_distance_nm=origin_snap_nm,
            warning_threshold_nm=threshold,
            exceeds_warning_threshold=origin_snap_nm > threshold,
        )
        destination_snap = EndpointSnap(
            requested_coordinate=requested_destination,
            snapped_coordinate=snapped_destination,
            snap_distance_nm=destination_snap_nm,
            warning_threshold_nm=threshold,
            exceeds_warning_threshold=destination_snap_nm > threshold,
        )
        antimeridian = any(
            abs(first[0] - second[0]) > 180
            for first, second in zip(geometry.coordinates, geometry.coordinates[1:], strict=False)
        )
        ratio = nautical_miles / geodesic_nm
        warnings = [NAVIGATIONAL_DISCLAIMER]
        if origin_snap.exceeds_warning_threshold:
            warnings.append(
                f"Origin graph snap distance {origin_snap_nm} NM exceeds the configured "
                f"{threshold} NM review threshold."
            )
        if destination_snap.exceeds_warning_threshold:
            warnings.append(
                f"Destination graph snap distance {destination_snap_nm} NM exceeds the configured "
                f"{threshold} NM review threshold."
            )
        if ratio > request.options.route_ratio_review_threshold:
            warnings.append(
                f"Maritime/geodesic ratio {ratio} exceeds the configured manual-review threshold "
                f"{request.options.route_ratio_review_threshold}; this is a review signal, "
                "not a validity rule."
            )
        if antimeridian:
            warnings.append(
                "Route geometry crosses the antimeridian; consumers must render the segment "
                "with dateline awareness."
            )
        result_hash = _canonical_hash(
            {
                "provider_km": str(provider_km),
                "nautical_miles": str(nautical_miles),
                "geometry": geometry.model_dump(mode="json"),
                "origin_snap": origin_snap.model_dump(mode="json"),
                "destination_snap": destination_snap.model_dump(mode="json"),
            }
        )
        fingerprint_input = {
            "provider_id": self.provider_id,
            "provider_version": self.provider_version,
            "network_version": self.network_version,
            "origin": requested_origin.model_dump(mode="json"),
            "destination": requested_destination.model_dump(mode="json"),
            "routing_options": request.options.model_dump(mode="json"),
            "result_hash": result_hash,
        }
        fingerprint = RouteCalculationFingerprint(
            provider_id=self.provider_id,
            provider_version=self.provider_version,
            network_version=self.network_version,
            origin=requested_origin,
            destination=requested_destination,
            routing_options=request.options,
            result_hash=result_hash,
            fingerprint=_canonical_hash(fingerprint_input),
        )
        return MaritimeRouteResult(
            route_id=request.route_id,
            status=RouteResolutionStatus.RESOLVED,
            provider_id=self.provider_id,
            provider_version=self.provider_version,
            network_id=self.network_id,
            network_version=self.network_version,
            network_sha256=self._network_sha256,
            origin=RouteEndpointResult(reference=origin, snap=origin_snap),
            destination=RouteEndpointResult(reference=destination, snap=destination_snap),
            geometry=geometry,
            distance=DistanceConversion(
                provider_value=provider_km,
                nautical_miles=nautical_miles,
            ),
            calculated_at=calculated_at,
            fingerprint=fingerprint,
            sanity_checks=RouteSanityChecks(
                geodesic_lower_bound_nm=geodesic_nm,
                maritime_to_geodesic_ratio=ratio,
                antimeridian_crossing=antimeridian,
            ),
            provenance=_provider_provenance(
                calculated_at,
                network_version=self.network_version,
                network_sha256=self._network_sha256,
            ),
            warnings=tuple(warnings),
        )
