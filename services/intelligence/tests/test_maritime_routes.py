"""Offline tests for reproducible SCGraph maritime routing."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from domain.enums import ProvenanceQuality
from domain.maritime_routes import (
    NAVIGATIONAL_DISCLAIMER,
    GeoJsonLineString,
    MaritimeRoutingOptions,
    RouteCoordinate,
    RouteDistanceRequest,
    RouteDistanceValidation,
    RouteEndpointRegistry,
    RouteFailureCode,
    RouteResolutionStatus,
    RouteValidationStatus,
)
from domain.voyage_economics import DistanceBasis
from routes.scgraph import (
    MARNET_NETWORK_VERSION,
    RouteEndpointNotFoundError,
    ScgraphMaritimeDistanceProvider,
    load_route_endpoint_registry,
)

FIXTURES = Path(__file__).parent / "fixtures"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SUBSET_GRAPH = FIXTURES / "marnet_tf_rc01_subset.graphjson"
SUBSET_SHA256 = "c2360219e94fa15d43dc411d6749606b14a1f185bb4c939383be1ce6b42a0601"
CALCULATED_AT = datetime(2026, 9, 5, tzinfo=UTC)


class StubGraph:
    def __init__(self, response: dict[str, object] | None = None) -> None:
        self.response = response or {}

    def get_shortest_path(self, **kwargs: object) -> dict[str, object]:
        del kwargs
        return self.response


def request(**updates: Any) -> RouteDistanceRequest:
    payload: dict[str, Any] = {
        "route_id": "TF-RC01-DBCT-PARADIP",
        "origin_location_id": "DBCT",
        "destination_location_id": "PORT-PARADIP",
    }
    payload.update(updates)
    return RouteDistanceRequest(**payload)


def provider(**updates: Any) -> ScgraphMaritimeDistanceProvider:
    kwargs: dict[str, Any] = {
        "network_path": SUBSET_GRAPH,
        "network_sha256": SUBSET_SHA256,
        "network_version": "marnet-3.4.1-tf-rc01-subset",
        "clock": lambda: CALCULATED_AT,
    }
    kwargs.update(updates)
    return ScgraphMaritimeDistanceProvider(**kwargs)


def test_endpoint_coordinates_preserve_asymmetric_authoritative_semantics() -> None:
    endpoints = {
        item.location_id: item for item in load_route_endpoint_registry().endpoints
    }
    assert set(endpoints) == {"DBCT", "PORT-PARADIP"}
    assert endpoints["DBCT"].coordinate_quality == (
        "AUTHORITATIVE_PILOT_BOARDING_REFERENCE"
    )
    assert endpoints["PORT-PARADIP"].coordinate_quality == (
        "AUTHORITATIVE_PORT_LEVEL_MARITIME_REFERENCE"
    )
    assert all(item.reference_point is not None for item in endpoints.values())
    assert all(
        item.reference_point is not None
        and item.reference_point.provenance.quality_class
        == ProvenanceQuality.AUTHORITATIVE
        and not item.reference_point.provenance.is_synthetic
        for item in endpoints.values()
    )


@pytest.mark.parametrize(
    ("field", "value"),
    (("latitude", 91), ("latitude", -91), ("longitude", 181), ("longitude", -181)),
)
def test_invalid_coordinates_are_rejected(field: str, value: float) -> None:
    payload = {"latitude": 0.0, "longitude": 0.0, field: value}
    with pytest.raises(ValidationError):
        RouteCoordinate(**payload)


def test_valid_route_has_provider_network_and_public_provenance() -> None:
    result = provider().distance(request())
    assert result.status == RouteResolutionStatus.RESOLVED
    assert result.provider_id == "SCGraph"
    assert result.provider_version == "3.4.1"
    assert result.network_id == "marnet"
    assert result.provenance.quality_class == ProvenanceQuality.PUBLIC_THIRD_PARTY
    assert result.provenance.is_synthetic is False


def test_distance_uses_explicit_kilometre_to_nautical_mile_conversion() -> None:
    result = provider().distance(request())
    assert result.distance is not None
    assert result.distance.provider_unit == "km"
    assert result.distance.method == "kilometres / 1.852"
    assert result.distance.nautical_miles == result.distance.provider_value / Decimal("1.852")
    assert result.distance.nautical_miles == Decimal("4916.595275967742440604751620")


def test_geometry_is_valid_geojson_longitude_latitude() -> None:
    geometry = provider().distance(request()).geometry
    assert geometry is not None
    assert geometry.type == "LineString"
    assert geometry.coordinates[0] == (149.35333333333332, -21.221666666666668)
    assert geometry.coordinates[-1] == (86.67426111111111, 20.26628611111111)
    assert len(geometry.coordinates) == 35


def test_repeated_route_has_stable_result_hash_and_fingerprint() -> None:
    route_provider = provider()
    first = route_provider.distance(request())
    second = route_provider.distance(request())
    assert first.fingerprint == second.fingerprint
    assert first.geometry == second.geometry
    assert first.distance == second.distance


def test_timestamp_does_not_change_route_fingerprint() -> None:
    early = provider(clock=lambda: CALCULATED_AT).distance(request())
    later = provider(clock=lambda: datetime(2026, 9, 6, tzinfo=UTC)).distance(request())
    assert early.calculated_at != later.calculated_at
    assert early.fingerprint == later.fingerprint


def test_snap_metadata_and_large_snap_warning_are_exposed() -> None:
    result = provider().distance(request())
    assert result.origin.snap is not None
    assert result.destination.snap is not None
    assert result.origin.snap.snap_distance_nm == Decimal(
        "38.58812233539595032397408207"
    )
    assert result.origin.snap.exceeds_warning_threshold is True
    assert result.destination.snap.snap_distance_nm < Decimal("17")
    assert result.destination.snap.exceeds_warning_threshold is False
    assert any("Origin graph snap distance" in item for item in result.warnings)


def test_snap_warning_threshold_is_configurable() -> None:
    options = MaritimeRoutingOptions(snap_warning_threshold_nm=Decimal("50"))
    result = provider().distance(request(options=options))
    assert result.origin.snap is not None
    assert result.origin.snap.exceeds_warning_threshold is False
    assert not any("graph snap distance" in item for item in result.warnings)


def test_geodesic_lower_bound_and_route_ratio_are_reported() -> None:
    checks = provider().distance(request()).sanity_checks
    assert checks is not None
    assert checks.geodesic_lower_bound_passed is True
    assert checks.geodesic_lower_bound_nm == Decimal("4441.774476500109611231101512")
    assert Decimal("1.10") < checks.maritime_to_geodesic_ratio < Decimal("1.11")


def test_route_classification_and_disclaimer_cannot_be_upgraded() -> None:
    result = provider().distance(request())
    assert result.route_classification == DistanceBasis.MARITIME_ROUTE_APPROXIMATION
    assert result.navigational_disclaimer == NAVIGATIONAL_DISCLAIMER
    assert NAVIGATIONAL_DISCLAIMER in result.warnings


def test_resolved_route_adapts_to_economics_with_matching_assumption() -> None:
    result = provider().distance(request())
    distance = result.as_sea_distance()
    assumption = result.as_economics_assumption()
    assert distance.basis == DistanceBasis.MARITIME_ROUTE_APPROXIMATION
    assert distance.input_reference == assumption.assumption_id
    assert distance.provenance == assumption.provenance == result.provenance
    assert assumption.notes == NAVIGATIONAL_DISCLAIMER


def test_same_origin_destination_is_explicitly_unresolved() -> None:
    result = provider().distance(
        request(destination_location_id="DBCT")
    )
    assert result.status == RouteResolutionStatus.UNRESOLVED
    assert result.failure_code == RouteFailureCode.SAME_ENDPOINT
    assert result.distance is None


def test_missing_coordinate_is_unresolved_not_invented() -> None:
    registry = load_route_endpoint_registry()
    missing = registry.endpoints[1].model_copy(update={"reference_point": None})
    custom = RouteEndpointRegistry(endpoints=(registry.endpoints[0], missing))
    result = provider(endpoints=custom).distance(request())
    assert result.status == RouteResolutionStatus.UNRESOLVED
    assert result.failure_code == RouteFailureCode.MISSING_ENDPOINT_COORDINATE
    assert result.geometry is None


def test_missing_graph_is_unresolved_without_geodesic_fallback(tmp_path: Path) -> None:
    result = provider(network_path=tmp_path / "missing.graphjson").distance(request())
    assert result.status == RouteResolutionStatus.UNRESOLVED
    assert result.failure_code == RouteFailureCode.ROUTE_UNAVAILABLE
    assert result.distance is None
    assert any("no network fallback" in item for item in result.warnings)


def test_corrupted_graph_is_rejected(tmp_path: Path) -> None:
    corrupted = tmp_path / "marnet.graphjson"
    corrupted.write_text("{}", encoding="utf-8")
    result = provider(network_path=corrupted).distance(request())
    assert result.failure_code == RouteFailureCode.CORRUPTED_NETWORK
    assert result.distance is None


def test_missing_provider_dependency_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(_: str) -> str:
        raise PackageNotFoundError

    monkeypatch.setattr("routes.scgraph.importlib.metadata.version", missing)
    result = provider().distance(request())
    assert result.failure_code == RouteFailureCode.MISSING_PROVIDER_DEPENDENCY
    assert result.distance is None


def test_provider_version_mismatch_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("routes.scgraph.importlib.metadata.version", lambda _: "3.5.0")
    result = provider().distance(request())
    assert result.failure_code == RouteFailureCode.PROVIDER_VERSION_MISMATCH
    assert result.distance is None


def test_unroutable_endpoint_snap_is_explicit_without_fallback() -> None:
    route_provider = provider()
    route_provider._graph = StubGraph(
        {"length": 9110.0, "coordinate_path": []}
    )
    result = route_provider.distance(request())
    assert result.failure_code == RouteFailureCode.ENDPOINT_CANNOT_BE_SNAPPED
    assert result.distance is None
    assert any("no geodesic fallback" in warning for warning in result.warnings)


def test_route_unavailable_is_explicit_without_fallback() -> None:
    route_provider = provider()
    route_provider._graph = StubGraph(
        {"length": 0, "coordinate_path": []}
    )
    result = route_provider.distance(request())
    assert result.failure_code == RouteFailureCode.ROUTE_UNAVAILABLE
    assert result.distance is None


def test_geodesic_lower_bound_failure_is_unresolved() -> None:
    route_provider = provider()
    route_provider._graph = StubGraph(
        {
            "length": 100.0,
            "coordinate_path": [
                [-21.266667, 149.316667],
                [-21.0, 150.0],
                [20.0, 86.7709],
                [20.26628611111111, 86.67426111111111],
            ],
        }
    )
    result = route_provider.distance(request())
    assert result.failure_code == RouteFailureCode.SANITY_CHECK_FAILED
    assert result.distance is None


def test_antimeridian_crossing_is_reported() -> None:
    route_provider = provider()
    route_provider._graph = StubGraph(
        {
            "length": 10000.0,
            "coordinate_path": [
                [-21.266667, 149.316667],
                [-21.0, 179.0],
                [20.0, -179.0],
                [20.26628611111111, 86.67426111111111],
            ],
        }
    )
    result = route_provider.distance(request())
    assert result.sanity_checks is not None
    assert result.sanity_checks.antimeridian_crossing is True
    assert any("antimeridian" in warning for warning in result.warnings)


def test_extreme_route_ratio_is_a_review_warning_not_a_validity_rule() -> None:
    route_provider = provider()
    route_provider._graph = StubGraph(
        {
            "length": 20000.0,
            "coordinate_path": [
                [-21.266667, 149.316667],
                [-21.0, 150.0],
                [20.0, 86.7709],
                [20.26628611111111, 86.67426111111111],
            ],
        }
    )
    result = route_provider.distance(request())
    assert result.status == RouteResolutionStatus.RESOLVED
    assert any("manual-review threshold" in warning for warning in result.warnings)


def test_unknown_endpoint_is_an_explicit_selection_error() -> None:
    with pytest.raises(RouteEndpointNotFoundError, match="Unknown maritime origin"):
        provider().distance(request(origin_location_id="PORT-NOT-INSTALLED"))


def test_passage_restrictions_are_rejected_instead_of_ignored() -> None:
    with pytest.raises(ValidationError, match="unsupported"):
        MaritimeRoutingOptions(excluded_passages=("malacca",))


def test_geojson_rejects_out_of_range_coordinate() -> None:
    with pytest.raises(ValidationError, match="valid longitude/latitude"):
        GeoJsonLineString(coordinates=((0, 0), (181, 0)))


def test_cross_provider_validation_can_remain_unresolved_without_fake_reference() -> None:
    validation = RouteDistanceValidation(
        primary_distance_nm=Decimal("4919.48"),
        status=RouteValidationStatus.UNRESOLVED,
    )
    assert validation.reference_distance_nm is None
    assert validation.absolute_difference_nm is None
    assert validation.reference_source is None


def test_runtime_route_is_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    def network_forbidden(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise AssertionError("runtime network access attempted")

    monkeypatch.setattr("routes.scgraph.urlopen", network_forbidden)
    result = provider().distance(request())
    assert result.status == RouteResolutionStatus.RESOLVED


def test_fixture_uses_a_distinct_version_from_production_network() -> None:
    result = provider().distance(request())
    assert result.network_version != MARNET_NETWORK_VERSION
    assert "subset" in result.network_version


def test_tf_rc01_reference_artifact_validates_and_preserves_warning() -> None:
    artifact = REPOSITORY_ROOT / "data/reference/routes/tf-rc01-dbct-paradip.json"
    from domain.maritime_routes import MaritimeRouteResult

    route = MaritimeRouteResult.model_validate_json(artifact.read_text(encoding="utf-8"))
    assert route.distance is not None
    assert route.distance.nautical_miles == Decimal("4919.489737383106911447084233")
    assert route.fingerprint is not None
    assert route.fingerprint.fingerprint == (
        "a63ede0bdf547eee1478e53cfc56ba7b97a679c986b98fa2a548f82a98fc17f2"
    )
    assert route.origin.snap is not None and route.origin.snap.exceeds_warning_threshold


def test_tf_rc01_v2_artifact_supersedes_but_does_not_overwrite_v1() -> None:
    from domain.maritime_routes import MaritimeRouteResult

    v1_path = REPOSITORY_ROOT / "data/reference/routes/tf-rc01-dbct-paradip.json"
    v2_path = REPOSITORY_ROOT / "data/reference/routes/tf-rc01-dbct-paradip-v2.json"
    v1 = MaritimeRouteResult.model_validate_json(v1_path.read_text(encoding="utf-8"))
    v2 = MaritimeRouteResult.model_validate_json(v2_path.read_text(encoding="utf-8"))
    assert v1.fingerprint is not None and v2.fingerprint is not None
    assert v2.lineage is not None
    assert v2.lineage.supersedes_fingerprint == v1.fingerprint.fingerprint
    assert v2.fingerprint.fingerprint == (
        "db8f3bcf2b7459c8d876ccbf65088b783d0d0a2213ebe2bc9709f74b5f594895"
    )
    assert v1.origin.snap is not None and v2.origin.snap is not None
    assert v2.origin.snap.snap_distance_nm < v1.origin.snap.snap_distance_nm
    assert v2.origin.snap.exceeds_warning_threshold is True


def test_v2_artifact_fingerprint_is_reproduced_offline() -> None:
    from domain.maritime_routes import MaritimeRouteResult

    artifact_path = REPOSITORY_ROOT / "data/reference/routes/tf-rc01-dbct-paradip-v2.json"
    artifact = MaritimeRouteResult.model_validate_json(
        artifact_path.read_text(encoding="utf-8")
    )
    recalculated = provider(
        clock=lambda: artifact.calculated_at,
        network_version=artifact.network_version,
    ).distance(
        request(route_id=artifact.route_id)
    )
    assert recalculated.fingerprint == artifact.fingerprint
    assert recalculated.distance == artifact.distance
