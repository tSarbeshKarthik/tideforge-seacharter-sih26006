"""Deterministic layered Visakhapatnam berth-feasibility tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from domain.entities import Vessel
from domain.enums import CommodityType, FeasibilityStatus, VesselSizeClass
from domain.port_operations import (
    AdjacentBerthContext,
    AuthoritativePortBerthFeasibilityRequest,
    AuthoritativePortSnapshot,
    BerthOperationalContext,
    MovementPeriod,
    PortSourceLayer,
)
from domain.provenance import SYNTHETIC_PROVENANCE
from feasibility import ReferenceSelectionError, assess_authoritative_port_berth
from ports import load_visakhapatnam_snapshot

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def snapshot() -> AuthoritativePortSnapshot:
    return load_visakhapatnam_snapshot(
        REPOSITORY_ROOT / "data/reference/ports/visakhapatnam.json"
    )


def request(
    *,
    commodity: CommodityType = CommodityType.COKING_COAL,
    berth_id: str = "VPA-BERTH-24",
    size_class: VesselSizeClass = VesselSizeClass.CAPESIZE,
    dwt: float | None = 180_000,
    loa: float | None = 285,
    beam: float | None = 45,
    draft: float | None = 17.5,
    context: BerthOperationalContext | None = None,
) -> AuthoritativePortBerthFeasibilityRequest:
    return AuthoritativePortBerthFeasibilityRequest(
        port_id="PORT-VISAKHAPATNAM",
        berth_id=berth_id,
        vessel=Vessel(
            name="SYNTHETIC TEST VESSEL",
            size_class=size_class,
            deadweight_tonnes=dwt,
            loa_metres=loa,
            beam_metres=beam,
            draft_laden_metres=draft,
            provenance=SYNTHETIC_PROVENANCE,
            notes="Synthetic vessel dimensions used only for deterministic tests.",
        ),
        commodity=commodity,
        operational_context=context or BerthOperationalContext(),
    )


def resolved_context(
    *,
    tide: bool | None = True,
    pilots: bool | None = True,
    occupied: bool = False,
) -> BerthOperationalContext:
    return BerthOperationalContext(
        movement_period=MovementPeriod.DAY,
        tide_requirement_confirmed=tide,
        two_pilots_confirmed=pilots,
        adjacent_berths=(AdjacentBerthContext(berth_code="OB-I", occupied=occupied),),
    )


def check(result, reason_code: str):  # type: ignore[no-untyped-def]
    return next(item for item in result.checks if item.reason_code == reason_code)


def test_coking_coal_is_feasible_only_via_direct_evidence(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    result = assess_authoritative_port_berth(request(context=resolved_context()), snapshot)
    assert check(result, "AUTHORITATIVE_OPERATIONAL_CARGO_EVIDENCE").status == (
        FeasibilityStatus.FEASIBLE
    )


def test_generic_coal_does_not_imply_an_unsupported_subtype(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    without_evidence = snapshot.model_copy(update={"cargo_evidence": ()})
    result = assess_authoritative_port_berth(
        request(commodity=CommodityType.PCI_COAL, context=resolved_context()),
        without_evidence,
    )
    assert check(result, "GENERIC_COAL_SUBTYPE_UNVERIFIED").status == (
        FeasibilityStatus.UNKNOWN
    )


@pytest.mark.parametrize(
    ("field", "value", "reason_code"),
    [
        ("loa", 300.1, "LOA_EXCEEDS_LIMIT"),
        ("beam", 50.1, "BEAM_EXCEEDS_LIMIT"),
    ],
)
def test_hard_physical_limit_excess_is_rejected(
    snapshot: AuthoritativePortSnapshot,
    field: str,
    value: float,
    reason_code: str,
) -> None:
    arguments = {field: value, "context": resolved_context()}
    result = assess_authoritative_port_berth(request(**arguments), snapshot)  # type: ignore[arg-type]
    assert result.overall_status == FeasibilityStatus.REJECTED
    assert check(result, reason_code).status == FeasibilityStatus.REJECTED


def test_higher_draft_is_case_by_case_not_a_fabricated_hard_rejection(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    result = assess_authoritative_port_berth(
        request(draft=18.2, context=resolved_context()), snapshot
    )
    assert check(result, "DRAFT_ABOVE_LIMIT_REQUIRES_AUTHORITY_REVIEW").status == (
        FeasibilityStatus.CONDITIONAL
    )


def test_current_overlay_wins_over_conflicting_static_field(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    original = snapshot.operational_overlays[0]
    limits = original.current_limits.model_copy(update={"max_loa_metres": 280.0})
    overlay = original.model_copy(update={"current_limits": limits})
    changed = snapshot.model_copy(update={"operational_overlays": (overlay,)})
    result = assess_authoritative_port_berth(
        request(loa=285, context=resolved_context()), changed
    )
    assert check(result, "LOA_EXCEEDS_LIMIT").limit_value == 280
    source = next(item for item in result.applied_constraints if item.field == "max_loa_metres")
    assert source.source_layer == PortSourceLayer.CURRENT_OPERATIONAL_RESTRICTION


def test_dwt_wording_is_not_treated_as_a_hard_maximum(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    result = assess_authoritative_port_berth(
        request(dwt=210_000, context=resolved_context()), snapshot
    )
    assert check(result, "DWT_CONFIGURATION_REFERENCE_NOT_HARD_MAXIMUM").status == (
        FeasibilityStatus.CONDITIONAL
    )
    assert not any(
        item.status == FeasibilityStatus.REJECTED
        and item.check.value == "DWT_REFERENCE"
        for item in result.checks
    )


@pytest.mark.parametrize(
    ("confirmed", "expected"),
    [
        (None, FeasibilityStatus.UNKNOWN),
        (False, FeasibilityStatus.REJECTED),
        (True, FeasibilityStatus.CONDITIONAL),
    ],
)
def test_tide_condition_uses_explicit_dynamic_context(
    snapshot: AuthoritativePortSnapshot,
    confirmed: bool | None,
    expected: FeasibilityStatus,
) -> None:
    result = assess_authoritative_port_berth(
        request(context=resolved_context(tide=confirmed)), snapshot
    )
    tide = next(item for item in result.checks if item.check.value == "TIDE")
    assert tide.status == expected


def test_two_pilot_trigger_requires_reported_arrangement(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    result = assess_authoritative_port_berth(
        request(context=resolved_context(pilots=False)), snapshot
    )
    assert result.overall_status == FeasibilityStatus.REJECTED
    assert check(result, "TWO_PILOTS_NOT_CONFIRMED").status == FeasibilityStatus.REJECTED


def test_night_two_pilot_rule_needs_movement_period(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    result = assess_authoritative_port_berth(request(), snapshot)
    assert check(result, "MOVEMENT_PERIOD_UNKNOWN").status == FeasibilityStatus.UNKNOWN


def test_missing_adjacent_berth_state_is_unknown(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    result = assess_authoritative_port_berth(request(), snapshot)
    assert result.overall_status == FeasibilityStatus.UNKNOWN
    assert check(result, "ADJACENT_BERTH_CONTEXT_UNKNOWN").status == (
        FeasibilityStatus.UNKNOWN
    )


def test_insufficient_adjacent_vessel_clearance_is_rejected(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    context = BerthOperationalContext(
        movement_period=MovementPeriod.DAY,
        tide_requirement_confirmed=True,
        two_pilots_confirmed=True,
        adjacent_berths=(
            AdjacentBerthContext(
                berth_code="OB-I",
                occupied=True,
                vessel_loa_metres=250,
                vessel_size_class=VesselSizeClass.PANAMAX,
                clearance_metres=44.9,
            ),
        ),
    )
    result = assess_authoritative_port_berth(request(context=context), snapshot)
    assert result.overall_status == FeasibilityStatus.REJECTED
    assert check(result, "ADJACENT_CLEARANCE_BELOW_MINIMUM").limit_value == 45


def test_capesize_at_vgcb_limits_adjacent_obi_loa(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    context = BerthOperationalContext(
        movement_period=MovementPeriod.DAY,
        tide_requirement_confirmed=True,
        two_pilots_confirmed=True,
        adjacent_berths=(
            AdjacentBerthContext(
                berth_code="OB-I",
                occupied=True,
                vessel_loa_metres=261,
                vessel_size_class=VesselSizeClass.PANAMAX,
                clearance_metres=45,
            ),
        ),
    )
    result = assess_authoritative_port_berth(request(context=context), snapshot)
    assert result.overall_status == FeasibilityStatus.REJECTED
    adjacent = [item for item in result.checks if item.check.value == "ADJACENT_BERTH"]
    assert any(
        item.limit_value == 260 and item.status == FeasibilityStatus.REJECTED
        for item in adjacent
    )


def test_all_resolved_vgcb_constraints_remain_conditional_on_authority(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    result = assess_authoritative_port_berth(request(context=resolved_context()), snapshot)
    assert result.overall_status == FeasibilityStatus.CONDITIONAL


def test_generic_engine_can_return_feasible_without_unresolved_conditions(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    berth = snapshot.berth("VPA-BERTH-01")
    assert berth is not None
    limits = berth.static_limits.model_copy(update={"max_beam_metres": 50.0})
    berth = berth.model_copy(update={"static_limits": limits})
    berths = tuple(berth if item.berth_id == berth.berth_id else item for item in snapshot.berths)
    complete = snapshot.model_copy(update={"berths": berths})
    result = assess_authoritative_port_berth(
        request(
            berth_id="VPA-BERTH-01",
            commodity=CommodityType.THERMAL_COAL,
            size_class=VesselSizeClass.PANAMAX,
            dwt=70_000,
            loa=220,
            beam=35,
            draft=13,
        ),
        complete,
    )
    assert result.overall_status == FeasibilityStatus.FEASIBLE


def test_unknown_port_berth_and_reference_are_not_silently_substituted(
    snapshot: AuthoritativePortSnapshot,
) -> None:
    with pytest.raises(ReferenceSelectionError, match="Unknown port"):
        assess_authoritative_port_berth(
            request().model_copy(update={"port_id": "PORT-NOT-INSTALLED"}), snapshot
        )
    with pytest.raises(ReferenceSelectionError, match="Unknown berth"):
        assess_authoritative_port_berth(
            request().model_copy(update={"berth_id": "VPA-BERTH-99"}), snapshot
        )
    with pytest.raises(ReferenceSelectionError, match="not the installed snapshot"):
        assess_authoritative_port_berth(
            request().model_copy(update={"reference_id": "stale-reference"}), snapshot
        )
