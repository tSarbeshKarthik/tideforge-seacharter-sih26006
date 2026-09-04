"""Deterministic tests for conservative DBCT terminal/vessel compatibility."""

from __future__ import annotations

from pathlib import Path

import pytest

from domain.entities import Vessel
from domain.enums import CommodityType, FeasibilityStatus, VesselSizeClass
from domain.port_reference import FeasibilityCheck
from domain.terminal_reference import (
    DbctTerminalReferenceSnapshot,
    DbctVesselCompatibilityRequest,
    DbctVesselCompatibilityResult,
)
from feasibility import ReferenceSelectionError, assess_dbct_vessel_compatibility
from ports.dbct import load_dbct_snapshot

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def snapshot() -> DbctTerminalReferenceSnapshot:
    return load_dbct_snapshot(REPOSITORY_ROOT / "data/reference/terminals/dbct.json")


def request(**vessel_values: float | None) -> DbctVesselCompatibilityRequest:
    return DbctVesselCompatibilityRequest(
        vessel=Vessel(
            name="Synthetic test vessel",
            size_class=VesselSizeClass.CAPESIZE,
            **vessel_values,
        ),
        commodity=CommodityType.COKING_COAL,
        berth_id="DBCT-BERTH-1",
    )


def check_by_name(result: DbctVesselCompatibilityResult, name: str) -> FeasibilityCheck:
    return next(check for check in result.checks if check.check.value == name)


def test_known_coking_coal_is_a_feasible_commodity_check() -> None:
    result = assess_dbct_vessel_compatibility(request(), snapshot())
    assert check_by_name(result, "COMMODITY").status == FeasibilityStatus.FEASIBLE


def test_unknown_vessel_particulars_are_not_inferred_from_class() -> None:
    result = assess_dbct_vessel_compatibility(request(), snapshot())
    assert result.overall_status == FeasibilityStatus.UNKNOWN
    assert check_by_name(result, "LOA").reason_code == "VESSEL_LOA_UNKNOWN"
    assert check_by_name(result, "BEAM").reason_code == "VESSEL_BEAM_UNKNOWN"
    assert check_by_name(result, "DRAFT").reason_code == "VESSEL_DRAFT_UNKNOWN"
    assert check_by_name(result, "DESIGN_VESSEL_TONNAGE").reason_code == "VESSEL_DWT_UNKNOWN"


def test_known_dimensions_remain_unknown_when_acceptance_limits_are_unpublished() -> None:
    result = assess_dbct_vessel_compatibility(
        request(loa_metres=290, beam_metres=45),
        snapshot(),
    )
    assert check_by_name(result, "LOA").status == FeasibilityStatus.UNKNOWN
    assert check_by_name(result, "BEAM").status == FeasibilityStatus.UNKNOWN


def test_design_depth_does_not_produce_draft_feasibility() -> None:
    result = assess_dbct_vessel_compatibility(request(draft_laden_metres=14.5), snapshot())
    draft = check_by_name(result, "DRAFT")
    assert draft.status == FeasibilityStatus.UNKNOWN
    assert draft.reason_code == "BERTH_DESIGN_DEPTH_NOT_DRAFT_LIMIT"
    assert draft.limit_value == 19.6


def test_design_vessel_value_produces_only_conditional_check() -> None:
    result = assess_dbct_vessel_compatibility(request(deadweight_tonnes=180_000), snapshot())
    tonnage = check_by_name(result, "DESIGN_VESSEL_TONNAGE")
    assert tonnage.status == FeasibilityStatus.CONDITIONAL
    assert "cannot be treated as directly comparable" in tonnage.reason


def test_unsupported_commodity_is_rejected() -> None:
    compatibility_request = request().model_copy(update={"commodity": CommodityType.LIMESTONE})
    result = assess_dbct_vessel_compatibility(compatibility_request, snapshot())
    assert result.overall_status == FeasibilityStatus.REJECTED
    assert check_by_name(result, "COMMODITY").reason_code == "TERMINAL_COMMODITY_UNSUPPORTED"


def test_terminal_confirmation_conditions_are_structured() -> None:
    result = assess_dbct_vessel_compatibility(request(), snapshot())
    assert [condition.code for condition in result.conditions] == [
        "DEPTH_REFERENCE_REQUIRES_UKC_AND_TIDE_ASSESSMENT",
        "TERMINAL_VESSEL_ACCEPTANCE_REQUIRED",
    ]


def test_wrong_reference_is_rejected() -> None:
    compatibility_request = request().model_copy(update={"reference_id": "stale-reference"})
    with pytest.raises(ReferenceSelectionError, match="not the installed DBCT snapshot"):
        assess_dbct_vessel_compatibility(compatibility_request, snapshot())
