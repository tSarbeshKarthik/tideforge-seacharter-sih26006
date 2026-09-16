"""Synthetic external foundation/API tests, including frozen reference independence."""

import hashlib
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from domain.cost_scope import CommercialCostScope
from domain.external_planning import ExecutionMode
from domain.external_planning import PlanningReason as R
from domain.external_planning import ReadinessStatus as S
from domain.procurement import ProcurementRequest
from forecasting.external_api import api_fixture_catalog
from forecasting.location_scope import ROOT, load_location_scope, route_is_resolved
from forecasting.procurement_readiness import assess_procurement_readiness
from forecasting.route_rate_readiness import (
    FixtureDataset,
    assess_route_rate_readiness,
    installed_fixture_catalog,
)
from main import app
from reference_cases import run_tf_rc01, run_tf_rc01_decision
from tests.external_planning_samples import (
    AS_OF,
    SOURCE,
    basis,
    fixture_row,
    procurement_request,
    route_request,
)


def catalog(**changes: Any) -> tuple[FixtureDataset, ...]:
    return (FixtureDataset(SOURCE, (fixture_row(**changes),)),)


def test_no_installed_data_no_model_no_forecast_or_clearance() -> None:
    assert installed_fixture_catalog() == ()
    result = assess_route_rate_readiness(route_request())
    assert result.data_readiness.status == S.DATA_REQUIRED
    assert result.data_readiness.eligible_fixture_count == 0
    assert result.data_readiness.earliest_fixture is None
    assert result.data_readiness.temporal_coverage_days is None
    assert result.model_readiness.model_id is result.model_readiness.forecast is None
    assert result.model_readiness.ready is False
    assert result.model_readiness.status == "NOT_READY"
    assert (
        result.model_readiness.reason
        == "No approved route-specific USD/MT forecasting model is installed."
    )
    assert result.operational_readiness.status == S.UNKNOWN


def test_eligible_data_never_promotes_model_or_operational_clearance() -> None:
    result = assess_route_rate_readiness(route_request(), catalog())
    data = result.data_readiness
    assert data.status == S.READY and data.eligible_fixture_count == 1
    assert data.earliest_fixture == data.latest_fixture
    assert data.temporal_coverage_days == 0 and data.statistical_sufficiency == "NOT_ASSESSED"
    assert data.rights_status.status == data.comparability_status.status == S.READY
    assert (
        result.model_readiness.forecast is None and result.operational_readiness.status == S.UNKNOWN
    )


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"destination_location_id": "PORT-DHAMRA"}, R.UNSUPPORTED_ROUTE),
        ({"origin_location_id": "COUNTRY-US"}, R.ROUTE_IDENTITY_UNRESOLVED),
        ({"vessel_class": "CAPESIZE"}, R.UNSUPPORTED_VESSEL_CLASS),
        ({"commodity": "LIMESTONE"}, R.UNSUPPORTED_COMMODITY),
        ({"route_definition_version": "another-version"}, R.UNSUPPORTED_ROUTE),
        ({"quantity_basis": "DRY_METRIC_TONNE"}, R.INCOMPATIBLE_COMMERCIAL_BASIS),
        ({"cargo_quantity_mt": 80000}, R.QUANTITY_OUTSIDE_OBSERVED_SUPPORT),
    ],
)
def test_scoped_support_is_explicit(changes: dict[str, Any], reason: R) -> None:
    result = assess_route_rate_readiness(route_request(**changes), catalog())
    assert result.data_readiness.status == S.DATA_REQUIRED
    assert reason in result.data_readiness.blocked_reasons


def test_rights_and_rejection_counts_are_exposed_without_private_rows() -> None:
    datasets = (
        FixtureDataset(
            SOURCE,
            (
                fixture_row(rights_valid_to="2026-06-01T00:00:00Z"),
                fixture_row(fixture_id="TEST-BAD", freight_rate_usd_per_mt=None),
            ),
        ),
    )
    result = assess_route_rate_readiness(route_request(), datasets)
    assert result.data_readiness.rejected_fixture_count == 1
    assert result.data_readiness.ineligible_fixture_count == 1
    assert result.data_readiness.rights_status.status == S.BLOCKED
    assert R.RIGHTS_EXPIRED in result.data_readiness.blocked_reasons
    assert "test://" not in result.data_readiness.model_dump_json()


def test_duplicate_source_manifests_cannot_bypass_revision_resolution() -> None:
    with pytest.raises(ValueError, match="CONFLICTING_REVISION"):
        assess_route_rate_readiness(route_request(), catalog() + catalog())


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": "2.0"},
        {"as_of": "2026-06-01T00:00:00"},
        {"fixing_horizon_start": "2026-05-01"},
        {"fixing_horizon_end": "2026-07-01"},
        {"shipment_window_end": "2026-06-01"},
        {"vessel_class": "ULTRAMAX"},
        {"cargo_quantity_mt": True},
        {"cargo_quantity_mt": float("nan")},
        {"destination_location_id": "TERMINAL-DBCT"},
    ],
)
def test_route_request_validation(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        route_request(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"total_cargo_quantity_mt": 0},
        {"total_cargo_quantity_mt": True},
        {"permitted_vessel_classes": []},
        {"permitted_vessel_classes": ["PANAMAX", "PANAMAX"]},
        {"preferred_vessel_classes": ["CAPESIZE"]},
        {"contract_horizon_end": "2026-06-01"},
        {"contract_horizon_start": "2026-05-01"},
        {"minimum_parcel_mt": 80000},
        {"maximum_parcel_mt": 70000},
        {"number_of_voyages": {"minimum": 3, "maximum": 3}},
        {"number_of_voyages": {"minimum": 1, "maximum": 1}},
        {"number_of_voyages": {"minimum": 2, "maximum": 1}},
        {"number_of_voyages": {"minimum": True, "maximum": 2}},
        {"delivery_requirements": []},
        {"delivery_requirements": [{"delivery_by": "2026-06-20", "quantity_mt": 200000}]},
        {"delivery_requirements": [{"delivery_by": "2026-09-20", "quantity_mt": 1000}]},
        {
            "inventory_requirements": {
                "current_stock_mt": 1,
                "minimum_stock_mt": 1,
                "daily_consumption_mt": 1,
                "measured_at": "2026-06-02T00:00:00Z",
            }
        },
    ],
)
def test_invalid_operator_constraints_fail_validation(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        procurement_request(**changes)


def test_missing_optional_values_remain_null_and_total_not_assumed_parcel() -> None:
    request = procurement_request(
        minimum_parcel_mt=None, maximum_parcel_mt=None, number_of_voyages=None
    )
    result = assess_procurement_readiness(request, catalog())
    assert result.route_rate_assessments == ()
    assert R.PARCEL_QUANTITY_REQUIRED in result.route_rate_data.reasons
    assert result.request.minimum_parcel_mt is None
    assert result.request.inventory_requirements is None
    assert result.recommendation is None


def test_single_voyage_explicitly_uses_total_quantity() -> None:
    request = procurement_request(
        total_cargo_quantity_mt=75000,
        minimum_parcel_mt=None,
        maximum_parcel_mt=None,
        number_of_voyages={"minimum": 1, "maximum": 1},
    )
    result = assess_procurement_readiness(request, catalog())
    assert result.route_rate_data.status == S.READY
    assert result.route_rate_assessments[0].request.cargo_quantity_mt == 75000


@pytest.mark.parametrize("voyages", [None, {"minimum": 1, "maximum": 2}])
def test_fractional_voyage_count_cannot_satisfy_exact_parcel(
    voyages: dict[str, int] | None,
) -> None:
    with pytest.raises(ValidationError, match="no integer voyage count"):
        procurement_request(total_cargo_quantity_mt=100000, number_of_voyages=voyages)


def test_all_four_classes_supported_and_independently_assessed() -> None:
    request = procurement_request(
        permitted_vessel_classes=["HANDYSIZE", "SUPRAMAX", "PANAMAX", "CAPESIZE"]
    )
    result = assess_procurement_readiness(request, catalog())
    assert len(result.route_rate_assessments) == 4
    assert sum(a.data_readiness.status == S.READY for a in result.route_rate_assessments) == 1
    assert result.route_rate_data.status == S.DATA_REQUIRED


def evidenced_request(mode: ExecutionMode, *, synthetic: bool = False) -> ProcurementRequest:
    raw = procurement_request(mode=mode).model_dump(mode="json")
    metadata = {"schema_version", "request_id", "mode", "as_of", "operator_evidence"}
    raw["operator_evidence"] = [
        {
            "field_name": name,
            "source_reference": "test://synthetic-operator-assertion",
            "available_at": AS_OF.isoformat(),
            "provenance_quality": "SYNTHETIC" if synthetic else "ENTERPRISE",
            "is_assumption": synthetic,
        }
        for name, value in raw.items()
        if name not in metadata and value is not None
    ]
    return ProcurementRequest.model_validate(raw)


def test_operator_evidence_does_not_make_execution_ready() -> None:
    request = evidenced_request(ExecutionMode.OPERATIONAL_DECISION_SUPPORT)
    result = assess_procurement_readiness(request)
    assert result.operator_request_validity.status == S.READY
    assert result.origin_operational_evidence.status == S.PARTIAL
    assert result.destination_operational_evidence.status == S.PARTIAL
    assert result.vessel_class_evidence.status == S.UNKNOWN
    assert result.voyage_economic_inputs.status == S.OPERATOR_INPUT_REQUIRED
    assert result.contract_inputs.status == S.PARTIAL
    assert result.optimization_readiness.status == result.execution_readiness.status == S.BLOCKED
    assert result.recommendation is None


@pytest.mark.parametrize("mode", list(ExecutionMode))
def test_operator_synthetic_assumptions_are_mode_governed(mode: ExecutionMode) -> None:
    result = assess_procurement_readiness(evidenced_request(mode, synthetic=True))
    expected = (
        S.OPERATOR_INPUT_REQUIRED if mode == ExecutionMode.OPERATIONAL_DECISION_SUPPORT else S.READY
    )
    assert result.operator_request_validity.status == expected
    assert result.execution_readiness.status == S.BLOCKED


def test_missing_unknown_or_future_operator_evidence_blocks_validity() -> None:
    assert (
        assess_procurement_readiness(procurement_request()).operator_request_validity.status
        == S.OPERATOR_INPUT_REQUIRED
    )
    raw = evidenced_request(ExecutionMode.RESEARCH_ANALYSIS).model_dump(mode="json")
    for change in ({"available_at": "2026-06-02T00:00:00Z"}, {"provenance_quality": "UNKNOWN"}):
        raw["operator_evidence"][0].update(change)
        result = assess_procurement_readiness(ProcurementRequest.model_validate(raw))
        assert result.operator_request_validity.status == S.OPERATOR_INPUT_REQUIRED


def test_location_registry_scope_is_not_clearance_or_fabricated_operational_data() -> None:
    registry = load_location_scope()
    ids = {location.location_id for location in registry.locations}
    assert {"COUNTRY-AU", "COUNTRY-US", "COUNTRY-MZ", "COUNTRY-RU", "COUNTRY-ID"} <= ids
    assert {
        "PORT-PARADIP",
        "PORT-VISAKHAPATNAM",
        "PORT-GANGAVARAM",
        "PORT-GOPALPUR",
        "PORT-DHAMRA",
        "AREA-SAGAR",
        "AREA-SANDHEADS",
        "PORT-HALDIA",
    } <= ids
    for location in registry.locations:
        if location.evidence_status == "REFERENCE_PRESENT":
            assert location.readiness_status == S.PARTIAL
            assert all((ROOT / path).is_file() for path in location.reference_paths)
        else:
            assert location.readiness_status == S.UNKNOWN and not location.reference_paths
        assert not {"draft", "berth", "coordinates", "loa", "beam"} & location.model_dump().keys()
    assert not route_is_resolved("COUNTRY-US", "PORT-PARADIP")
    assert not route_is_resolved("TERMINAL-DBCT", "AREA-SANDHEADS")
    result = assess_procurement_readiness(
        procurement_request(destination_location_id="PORT-HALDIA")
    )
    assert result.destination_operational_evidence.status == S.UNKNOWN
    assert R.EVIDENCE_REQUIRED in result.destination_operational_evidence.reasons


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "self_inclusion", "no_freight"])
def test_cost_scope_requires_complete_nonduplicated_partition(mutation: str) -> None:
    scope = basis()["cost_scope"]
    if mutation == "missing":
        scope["allocations"].pop()
    elif mutation == "duplicate":
        scope["allocations"].append(scope["allocations"][0])
    elif mutation == "self_inclusion":
        scope["allocations"][0]["treatment"] = "INCLUDED_IN_FREIGHT"
    else:
        scope["allocations"][0]["treatment"] = "EXCLUDED"
        scope["allocations"][1]["treatment"] = "INCLUDED_IN_FREIGHT"
    with pytest.raises(ValidationError):
        CommercialCostScope.model_validate(scope)


def test_api_typed_responses_and_no_scope_substitution() -> None:
    client = TestClient(app)
    for path, request in (
        ("/v1/freight/route-rate/readiness", route_request(destination_location_id="PORT-HALDIA")),
        ("/v1/procurement/readiness", procurement_request(destination_location_id="PORT-HALDIA")),
    ):
        response = client.post(path, json=request.model_dump(mode="json"))
        assert response.status_code == 200
        payload = response.json()
        assert payload["schema_version"] == "1.0"
        assert payload["request"]["destination_location_id"] == "PORT-HALDIA"
        assert "TF-RC01" not in response.text
    assert client.post("/v1/freight/route-rate/forecast", json={}).status_code == 422


def test_api_rejects_missing_input_and_caller_supplied_training_evidence() -> None:
    client = TestClient(app)
    for path, request in (
        ("/v1/freight/route-rate/readiness", route_request()),
        ("/v1/procurement/readiness", procurement_request()),
    ):
        assert client.post(path, json={}).status_code == 422
        raw = request.model_dump(mode="json")
        raw["fixtures"] = [fixture_row()]
        response = client.post(path, json=raw)
        assert response.status_code == 422
        assert response.json()["detail"][0]["type"] == "extra_forbidden"


def test_api_with_test_catalog_still_has_no_model() -> None:
    app.dependency_overrides[api_fixture_catalog] = lambda: catalog()
    try:
        response = TestClient(app).post(
            "/v1/freight/route-rate/readiness", json=route_request().model_dump(mode="json")
        )
        assert response.status_code == 200
        assert response.json()["data_readiness"]["eligible_fixture_count"] == 1
        assert response.json()["model_readiness"]["forecast"] is None
    finally:
        app.dependency_overrides.pop(api_fixture_catalog)


def test_external_calls_leave_complete_reference_outputs_unchanged() -> None:
    assess_route_rate_readiness(route_request(), catalog())
    assess_procurement_readiness(procurement_request(), catalog())
    decision = run_tf_rc01_decision()
    voyage = run_tf_rc01()
    assert hashlib.sha256(decision.model_dump_json().encode()).hexdigest() == (
        "a6953df963993d65ba54c20d2040587a30eeb075095a1382fdce8b90f6f9a0ee"
    )
    assert hashlib.sha256(voyage.model_dump_json().encode()).hexdigest() == (
        "aba70c075345885a23541580b9f9ad9368ff05d6bdc16684076b3ed7415761e8"
    )
