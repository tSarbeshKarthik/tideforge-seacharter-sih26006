"""Conservative DBCT terminal/vessel compatibility decision support."""

from __future__ import annotations

from domain.enums import FeasibilityStatus
from domain.port_reference import FeasibilityCheck, FeasibilityCheckName
from domain.terminal_reference import (
    DbctCompatibilityCondition,
    DbctTerminalReferenceSnapshot,
    DbctVesselCompatibilityRequest,
    DbctVesselCompatibilityResult,
)
from feasibility.vessel_berth import (
    ReferenceSelectionError,
    aggregate_feasibility_status,
)


def _unpublished_dimension_check(
    check_name: FeasibilityCheckName,
    actual: float | None,
) -> FeasibilityCheck:
    label = check_name.value
    if actual is None:
        return FeasibilityCheck(
            check=check_name,
            status=FeasibilityStatus.UNKNOWN,
            reason_code=f"VESSEL_{label}_UNKNOWN",
            reason=f"Vessel {label} is unknown; no value is inferred from class or DWT.",
        )
    return FeasibilityCheck(
        check=check_name,
        status=FeasibilityStatus.UNKNOWN,
        reason_code=f"DBCT_ADMISSIBLE_{label}_LIMIT_UNPUBLISHED",
        reason=(
            f"Vessel {label} is {actual:g} m, but the parsed official source does not "
            f"publish an admissible DBCT vessel {label} limit."
        ),
        actual_value=actual,
    )


def _commodity_check(
    request: DbctVesselCompatibilityRequest,
    snapshot: DbctTerminalReferenceSnapshot,
) -> FeasibilityCheck:
    if request.commodity in snapshot.terminal.normalized_commodities:
        return FeasibilityCheck(
            check=FeasibilityCheckName.COMMODITY,
            status=FeasibilityStatus.FEASIBLE,
            reason_code="TERMINAL_COMMODITY_MATCH",
            reason=(
                f"Requested {request.commodity.value} matches DBCT's direct official "
                "coking-coal source statement."
            ),
            actual_value=request.commodity.value,
            limit_value=", ".join(
                commodity.value for commodity in snapshot.terminal.normalized_commodities
            ),
        )
    return FeasibilityCheck(
        check=FeasibilityCheckName.COMMODITY,
        status=FeasibilityStatus.REJECTED,
        reason_code="TERMINAL_COMMODITY_UNSUPPORTED",
        reason=(
            f"Requested {request.commodity.value} is not supported by DBCT's normalized "
            "official commodity evidence in this snapshot."
        ),
        actual_value=request.commodity.value,
        limit_value=", ".join(
            commodity.value for commodity in snapshot.terminal.normalized_commodities
        ),
    )


def _draft_reference_check(
    request: DbctVesselCompatibilityRequest,
    snapshot: DbctTerminalReferenceSnapshot,
) -> FeasibilityCheck:
    actual = request.vessel.draft_laden_metres
    berth = snapshot.berth(request.berth_id)
    if berth is None:
        raise ReferenceSelectionError(f"Unknown DBCT berth identifier: {request.berth_id}")
    if actual is None:
        return FeasibilityCheck(
            check=FeasibilityCheckName.DRAFT,
            status=FeasibilityStatus.UNKNOWN,
            reason_code="VESSEL_DRAFT_UNKNOWN",
            reason="Vessel DRAFT is unknown; no value is inferred from class or DWT.",
            limit_value=berth.berth_design_depth_metres,
        )
    relative_position = "below" if actual < berth.berth_design_depth_metres else "at or above"
    return FeasibilityCheck(
        check=FeasibilityCheckName.DRAFT,
        status=FeasibilityStatus.UNKNOWN,
        reason_code="BERTH_DESIGN_DEPTH_NOT_DRAFT_LIMIT",
        reason=(
            f"Vessel draft {actual:g} m is {relative_position} the published "
            f"{berth.berth_design_depth_metres:g} m LAT berth design depth, but design "
            "depth is not an admissible vessel-draft limit and UKC/tide rules are absent."
        ),
        actual_value=actual,
        limit_value=berth.berth_design_depth_metres,
    )


def _design_tonnage_check(
    request: DbctVesselCompatibilityRequest,
    snapshot: DbctTerminalReferenceSnapshot,
) -> FeasibilityCheck:
    actual = request.vessel.deadweight_tonnes
    reference = snapshot.design_vessel_reference
    if actual is None:
        return FeasibilityCheck(
            check=FeasibilityCheckName.DESIGN_VESSEL_TONNAGE,
            status=FeasibilityStatus.UNKNOWN,
            reason_code="VESSEL_DWT_UNKNOWN",
            reason="Vessel DWT is unknown; no tonnage is inferred from vessel class.",
            limit_value=reference.tonnes,
        )
    return FeasibilityCheck(
        check=FeasibilityCheckName.DESIGN_VESSEL_TONNAGE,
        status=FeasibilityStatus.CONDITIONAL,
        reason_code="DESIGN_VESSEL_REFERENCE_REQUIRES_TERMINAL_CONFIRMATION",
        reason=(
            f"Vessel DWT is {actual:g} t and the source states a {reference.tonnes:g} t "
            "Design Vessel Maximum, but these values cannot be treated as directly "
            "comparable because the source does not identify the design value's tonnage "
            "basis or define it as an absolute legal DWT acceptance limit."
        ),
        actual_value=actual,
        limit_value=reference.tonnes,
    )


def assess_dbct_vessel_compatibility(
    request: DbctVesselCompatibilityRequest,
    snapshot: DbctTerminalReferenceSnapshot,
) -> DbctVesselCompatibilityResult:
    """Assess only facts supported by DBCT's authoritative snapshot."""
    if request.reference_id is not None and request.reference_id != snapshot.reference_id:
        raise ReferenceSelectionError(
            f"Requested reference {request.reference_id!r} is not the installed DBCT snapshot."
        )
    if snapshot.berth(request.berth_id) is None:
        raise ReferenceSelectionError(f"Unknown DBCT berth identifier: {request.berth_id}")

    checks = [
        _commodity_check(request, snapshot),
        _unpublished_dimension_check(FeasibilityCheckName.LOA, request.vessel.loa_metres),
        _unpublished_dimension_check(FeasibilityCheckName.BEAM, request.vessel.beam_metres),
        _draft_reference_check(request, snapshot),
        _design_tonnage_check(request, snapshot),
    ]
    conditions = (
        DbctCompatibilityCondition(
            code="DEPTH_REFERENCE_REQUIRES_UKC_AND_TIDE_ASSESSMENT",
            description=(
                "Published design/channel/manoeuvring depths cannot independently establish "
                "admissible vessel draft."
            ),
            source_semantic="BERTH_DESIGN_DEPTH",
        ),
        DbctCompatibilityCondition(
            code="TERMINAL_VESSEL_ACCEPTANCE_REQUIRED",
            description=(
                "The design-vessel reference is not an absolute legal DWT acceptance limit."
            ),
            source_semantic="DESIGN_VESSEL_MAXIMUM",
        ),
    )
    return DbctVesselCompatibilityResult(
        reference_id=snapshot.reference_id,
        port_id=snapshot.port.port_id,
        terminal_id=snapshot.terminal.terminal_id,
        berth_id=request.berth_id,
        overall_status=aggregate_feasibility_status(checks),
        checks=tuple(checks),
        conditions=conditions,
        reasons=tuple(check.reason for check in checks),
        source_provenance=snapshot.source.provenance,
    )
