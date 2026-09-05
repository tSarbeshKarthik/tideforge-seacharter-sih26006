"""Offline Phase D3 tests for the synthetic TF-RC01 reference calculation."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from domain.entities import Vessel
from domain.enums import FeasibilityStatus, ProvenanceQuality, VesselSizeClass
from domain.maritime_routes import MaritimeRouteResult
from domain.provenance import SYNTHETIC_PROVENANCE, UNKNOWN_PROVENANCE, Provenance
from domain.reference_cases import (
    TF_RC01_BANNER,
    ScenarioInputClass,
    ScenarioInputRecord,
    TfRc01ScenarioInput,
)
from reference_cases import load_tf_rc01_result, run_tf_rc01

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
INPUT_PATH = REPOSITORY_ROOT / "data/reference/scenarios/tf-rc01-base-v1-input.json"
RESULT_PATH = REPOSITORY_ROOT / "data/reference/scenarios/tf-rc01-base-v1-result.json"
ROUTE_PATH = REPOSITORY_ROOT / "data/reference/routes/tf-rc01-dbct-paradip-v2.json"


def _modified_input(tmp_path: Path, update: object) -> Path:
    payload = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    update(payload)
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_hay_point_bravo_minutes_convert_to_committed_decimal_coordinates() -> None:
    route = MaritimeRouteResult.model_validate_json(ROUTE_PATH.read_text(encoding="utf-8"))
    point = route.origin.reference.reference_point
    assert point is not None
    expected_latitude = -(Decimal(21) + Decimal("13.3") / 60)
    expected_longitude = Decimal(149) + Decimal("21.2") / 60
    assert abs(Decimal(str(point.latitude)) - expected_latitude) < Decimal("2e-15")
    assert abs(Decimal(str(point.longitude)) - expected_longitude) < Decimal("2e-14")
    assert point.semantic == "PILOT_BOARDING_REFERENCE"


def test_hay_point_bravo_retains_authoritative_pilotage_provenance() -> None:
    route = MaritimeRouteResult.model_validate_json(ROUTE_PATH.read_text(encoding="utf-8"))
    point = route.origin.reference.reference_point
    assert point is not None
    assert point.provenance.quality_class == ProvenanceQuality.AUTHORITATIVE
    assert point.provenance.publisher is not None
    assert "Maritime Safety Queensland" in point.provenance.publisher
    assert "not a DBCT berth" in (point.provenance.notes or "")


def test_paradip_stays_port_level_and_no_pilot_coordinate_is_invented() -> None:
    route = MaritimeRouteResult.model_validate_json(ROUTE_PATH.read_text(encoding="utf-8"))
    point = route.destination.reference.reference_point
    assert point is not None
    assert point.semantic == "PORT_LEVEL_MARITIME_REFERENCE"
    assert "no pilot coordinate is derived or invented" in (
        route.destination.reference.notes or ""
    )
    assert point.latitude == 20.26628611111111
    assert point.longitude == 86.67426111111111


def test_synthetic_reference_vessel_has_explicit_particulars_and_no_imo() -> None:
    scenario = TfRc01ScenarioInput.model_validate_json(INPUT_PATH.read_text(encoding="utf-8"))
    vessel = scenario.vessel
    assert vessel.name == "TF-SYN-PANAMAX-01"
    assert vessel.imo_number is None
    assert vessel.deadweight_tonnes == 82000
    assert vessel.loa_metres == 229
    assert vessel.beam_metres == 32.26
    assert vessel.draft_laden_metres == 14
    assert vessel.provenance.is_synthetic


def test_synthetic_vessel_cannot_receive_a_real_imo_identity() -> None:
    with pytest.raises(ValidationError, match="must not receive an IMO"):
        Vessel(
            imo_number="9074729",
            name="TF-SYN-INVALID",
            size_class=VesselSizeClass.PANAMAX,
            provenance=SYNTHETIC_PROVENANCE,
        )


def test_scenario_classification_requires_synthetic_provenance() -> None:
    with pytest.raises(ValidationError, match="require synthetic provenance"):
        ScenarioInputRecord(
            input_id="ASSUMP-INVALID",
            label="Invalid relabelling",
            classification=ScenarioInputClass.SCENARIO_ASSUMPTION,
            value_description="value",
            provenance=Provenance(quality_class=ProvenanceQuality.AUTHORITATIVE),
        )


def test_authoritative_fact_cannot_be_relabelled_synthetic() -> None:
    with pytest.raises(ValidationError, match="established non-synthetic"):
        ScenarioInputRecord(
            input_id="FACT-INVALID",
            label="Invalid relabelling",
            classification=ScenarioInputClass.AUTHORITATIVE_OBSERVED,
            value_description="value",
            provenance=SYNTHETIC_PROVENANCE,
        )


def test_unknown_input_must_remain_unresolved() -> None:
    with pytest.raises(ValidationError, match="leave value_description unresolved"):
        ScenarioInputRecord(
            input_id="UNKNOWN-INVALID",
            label="Invented unknown",
            classification=ScenarioInputClass.UNKNOWN,
            value_description="fake zero",
            provenance=UNKNOWN_PROVENANCE,
        )


def test_feasibility_runs_before_complete_analytical_economics() -> None:
    result = run_tf_rc01()
    assert result.feasibility_gate.evaluation_order == (
        "ORIGIN_AND_DESTINATION_FEASIBILITY_BEFORE_VOYAGE_ECONOMICS"
    )
    assert result.origin_feasibility.overall_status == FeasibilityStatus.UNKNOWN
    assert result.destination_feasibility.overall_status == FeasibilityStatus.FEASIBLE
    assert result.feasibility_gate.aggregate_status == FeasibilityStatus.UNKNOWN
    assert result.analytical_economics_completed is True
    assert result.operationally_executable is False
    assert result.economics_result is not None
    assert result.economics_result.completeness_status == "COMPLETE"
    assert result.economics_result.executable is False


def test_rejected_destination_blocks_economics(tmp_path: Path) -> None:
    path = _modified_input(
        tmp_path,
        lambda payload: payload["vessel"].update({"draft_laden_metres": 17.0}),
    )
    result = run_tf_rc01(path)
    assert result.destination_feasibility.overall_status == FeasibilityStatus.REJECTED
    assert result.feasibility_gate.permits_analytical_economics is False
    assert result.analytical_economics_completed is False
    assert result.economics_result is None


def test_conditional_destination_status_is_preserved(tmp_path: Path) -> None:
    path = _modified_input(
        tmp_path,
        lambda payload: payload["vessel"].update({"draft_laden_metres": 16.0}),
    )
    result = run_tf_rc01(path)
    assert result.destination_feasibility.overall_status == FeasibilityStatus.CONDITIONAL
    assert result.economics_result is not None
    assert result.economics_result.feasibility_status == FeasibilityStatus.UNKNOWN


def test_missing_cost_section_remains_missing_and_prevents_total(tmp_path: Path) -> None:
    def remove_other(payload: dict[str, object]) -> None:
        sections = payload["cost_sections"]
        assert isinstance(sections, list)
        payload["cost_sections"] = [
            section for section in sections if section["section_type"] != "OTHER"
        ]

    result = run_tf_rc01(_modified_input(tmp_path, remove_other))
    assert result.economics_result is not None
    assert "cost_section:OTHER" in result.economics_result.missing_inputs
    assert result.economics_result.total_voyage_cost is None


def test_synthetic_port_costs_stay_visible_in_result_lineage() -> None:
    result = run_tf_rc01()
    assert result.economics_result is not None
    port_lines = [
        line
        for line in result.economics_result.cost_lines
        if line.cost_line_id.startswith("TFRC01-")
    ]
    assert len(port_lines) == 8
    assert all(provenance.is_synthetic for line in port_lines for provenance in line.provenance)
    assert all("Synthetic" in line.description for line in port_lines)


def test_reference_economics_are_deterministic_and_not_market_freight() -> None:
    first = run_tf_rc01()
    second = run_tf_rc01()
    assert first == second
    assert first.economics_result is not None
    assert first.economics_result.total_voyage_cost == Decimal(
        "952659.5238357527546796256299"
    )
    assert first.economics_result.implied_voyage_economic_cost_per_delivered_tonne == (
        Decimal("12.70212698447670339572834173")
    )
    assert first.economics_result.market_freight_rate is None
    assert first.economics_result.quoted_market_freight is None


def test_result_artifact_matches_fresh_offline_execution() -> None:
    committed = load_tf_rc01_result()
    assert committed == run_tf_rc01()
    assert committed.banner == TF_RC01_BANNER
    assert committed.synthetic_content.synthetic_record_percentage == Decimal("55")
    assert committed.synthetic_content.decision_safe is False


def test_result_timeline_discloses_each_deterministic_component() -> None:
    result = load_tf_rc01_result()
    assert result.economics_result is not None
    timeline = result.economics_result.timeline
    assert timeline.ballast_sea_days is None
    assert timeline.laden_sea_days == Decimal(
        "16.38865091989247480201583873"
    )
    assert timeline.loading_days == Decimal("0.78125")
    assert timeline.discharge_days == Decimal("1.041666666666666666666666667")
    assert timeline.loading_wait_days == Decimal("0.5")
    assert timeline.discharge_wait_days == Decimal("0.75")
    assert timeline.other_port_wait_days == Decimal("0.25")
    assert timeline.total_voyage_days == Decimal("19.71156758655914146868250540")


def test_reference_case_api_returns_checked_in_synthetic_banner() -> None:
    from main import app

    response = TestClient(app).get("/v1/reference-cases/tf-rc01")
    assert response.status_code == 200
    body = response.json()
    assert body["banner"] == TF_RC01_BANNER
    assert body["status"] == "CALCULATED_WITH_FEASIBILITY_CAVEATS"
    assert body["operationally_executable"] is False
    assert body["economics_result"]["market_freight_rate"] is None
