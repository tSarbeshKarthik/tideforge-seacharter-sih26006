"""Deterministic vessel/berth feasibility and aggregation tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from domain.entities import Vessel
from domain.enums import CommodityType, FeasibilityStatus, VesselSizeClass
from domain.port_reference import VesselBerthFeasibilityRequest
from feasibility import ReferenceSelectionError, assess_vessel_berth
from ports import load_snapshot

SNAPSHOT_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "reference" / "ports" / "paradip.json"
)


def vessel(**overrides: object) -> Vessel:
    values: dict[str, object] = {
        "name": "MV Deterministic Test",
        "size_class": VesselSizeClass.CAPESIZE,
        "loa_metres": 299.0,
        "beam_metres": 45.0,
        "draft_laden_metres": 15.0,
    }
    values.update(overrides)
    return Vessel(**values)


def assess(
    *,
    selected_vessel: Vessel | None = None,
    commodity: CommodityType = CommodityType.COKING_COAL,
    berth_id: str = "PPA-BERTH-03",
):  # type: ignore[no-untyped-def]
    request = VesselBerthFeasibilityRequest(
        vessel=selected_vessel or vessel(),
        commodity=commodity,
        berth_id=berth_id,
    )
    return assess_vessel_berth(request, load_snapshot(SNAPSHOT_PATH))


class TestPhysicalChecks:
    @pytest.mark.parametrize(
        ("field", "value", "expected"),
        [
            ("loa_metres", 300.0, FeasibilityStatus.FEASIBLE),
            ("loa_metres", 300.1, FeasibilityStatus.REJECTED),
            ("loa_metres", None, FeasibilityStatus.UNKNOWN),
            ("beam_metres", 46.0, FeasibilityStatus.FEASIBLE),
            ("beam_metres", 46.1, FeasibilityStatus.REJECTED),
            ("beam_metres", None, FeasibilityStatus.UNKNOWN),
            ("draft_laden_metres", 15.9, FeasibilityStatus.FEASIBLE),
            ("draft_laden_metres", 16.1, FeasibilityStatus.REJECTED),
            ("draft_laden_metres", None, FeasibilityStatus.UNKNOWN),
        ],
    )
    def test_fit_exceed_and_unknown(
        self,
        field: str,
        value: float | None,
        expected: FeasibilityStatus,
    ) -> None:
        result = assess(selected_vessel=vessel(**{field: value}))
        check_name = "DRAFT" if field == "draft_laden_metres" else field.split("_")[0].upper()
        check = next(item for item in result.checks if item.check == check_name)
        assert check.status == expected

    def test_no_dimensions_inferred_from_vessel_class_or_dwt(self) -> None:
        result = assess(
            selected_vessel=vessel(
                deadweight_tonnes=180_000,
                loa_metres=None,
                beam_metres=None,
                draft_laden_metres=None,
            )
        )
        dimension_checks = [
            check for check in result.checks if check.check in {"LOA", "BEAM", "DRAFT"}
        ]
        assert all(check.status == FeasibilityStatus.UNKNOWN for check in dimension_checks)

    def test_coking_coal_matches_berth_03(self) -> None:
        check = assess().checks[0]
        assert check.status == FeasibilityStatus.FEASIBLE
        assert check.reason_code == "COMMODITY_MATCH"

    def test_thermal_coal_is_not_compatible_with_coking_coal(self) -> None:
        result = assess(commodity=CommodityType.THERMAL_COAL)
        assert result.checks[0].status == FeasibilityStatus.REJECTED

    def test_general_dry_bulk_does_not_imply_coking_coal_compatibility(self) -> None:
        result = assess(berth_id="PPA-BERTH-10")
        assert result.checks[0].status == FeasibilityStatus.UNKNOWN


class TestConditionsAndAggregation:
    def test_high_tide_boundary_is_conditional(self) -> None:
        result = assess(selected_vessel=vessel(draft_laden_metres=16.0))
        assert result.overall_status == FeasibilityStatus.CONDITIONAL
        assert result.conditions[0].code == "HIGH_TIDE_BERTHING"
        assert "No tide-window calculation" in next(
            check.reason for check in result.checks if check.check == "DRAFT"
        )

    def test_conditional_extension_above_tabulated_draft(self) -> None:
        result = assess(
            selected_vessel=vessel(draft_laden_metres=15.0),
            commodity=CommodityType.THERMAL_COAL,
            berth_id="PPA-BERTH-05",
        )
        draft = next(check for check in result.checks if check.check == "DRAFT")
        assert draft.status == FeasibilityStatus.CONDITIONAL

    def test_rejected_precedes_unknown_and_conditional(self) -> None:
        result = assess(
            selected_vessel=vessel(loa_metres=301, beam_metres=None, draft_laden_metres=16)
        )
        assert result.overall_status == FeasibilityStatus.REJECTED

    def test_unknown_precedes_conditional(self) -> None:
        result = assess(selected_vessel=vessel(beam_metres=None, draft_laden_metres=16))
        assert result.overall_status == FeasibilityStatus.UNKNOWN

    def test_conditional_precedes_feasible(self) -> None:
        result = assess(selected_vessel=vessel(draft_laden_metres=16))
        assert result.overall_status == FeasibilityStatus.CONDITIONAL

    def test_all_supported_checks_fit(self) -> None:
        result = assess()
        assert result.overall_status == FeasibilityStatus.FEASIBLE
        assert len(result.checks) == 4

    def test_results_include_structured_reasons_and_provenance(self) -> None:
        result = assess()
        assert len(result.reasons) == len(result.checks)
        assert all(check.reason_code and check.reason for check in result.checks)
        assert result.source_provenance.quality_class == "AUTHORITATIVE"

    def test_unknown_berth_is_not_guessed(self) -> None:
        with pytest.raises(ReferenceSelectionError, match="Unknown berth"):
            assess(berth_id="PPA-BERTH-99")

    def test_reference_mismatch_is_rejected(self) -> None:
        request = VesselBerthFeasibilityRequest(
            vessel=vessel(),
            commodity=CommodityType.COKING_COAL,
            berth_id="PPA-BERTH-03",
            reference_id="some-other-snapshot",
        )
        with pytest.raises(ReferenceSelectionError, match="not the installed snapshot"):
            assess_vessel_berth(request, load_snapshot(SNAPSHOT_PATH))
