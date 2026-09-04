"""Deterministic vessel-to-berth feasibility checks for reference snapshots."""

from __future__ import annotations

from domain.enums import CommodityType, FeasibilityStatus
from domain.port_reference import (
    BerthCondition,
    BerthReference,
    FeasibilityCheck,
    FeasibilityCheckName,
    PortReferenceSnapshot,
    VesselBerthFeasibilityRequest,
    VesselBerthFeasibilityResult,
)


class ReferenceSelectionError(ValueError):
    """The requested snapshot or berth was not found."""


_SEVERITY = {
    FeasibilityStatus.FEASIBLE: 0,
    FeasibilityStatus.CONDITIONAL: 1,
    FeasibilityStatus.UNKNOWN: 2,
    FeasibilityStatus.REJECTED: 3,
}


def aggregate_feasibility_status(
    checks: list[FeasibilityCheck] | tuple[FeasibilityCheck, ...],
) -> FeasibilityStatus:
    """Apply the shared conservative status precedence."""
    return max((check.status for check in checks), key=_SEVERITY.__getitem__)


def _commodity_check(
    berth: BerthReference,
    commodity: CommodityType,
) -> FeasibilityCheck:
    normalized = berth.normalized_commodities
    if not normalized:
        return FeasibilityCheck(
            check=FeasibilityCheckName.COMMODITY,
            status=FeasibilityStatus.UNKNOWN,
            reason_code="COMMODITY_CLASSIFICATION_UNSUPPORTED",
            reason=(
                f"Source commodity {berth.source_commodity!r} has no safe canonical "
                "compatibility mapping."
            ),
            actual_value=commodity.value,
            limit_value=berth.source_commodity,
        )
    if commodity in normalized:
        return FeasibilityCheck(
            check=FeasibilityCheckName.COMMODITY,
            status=FeasibilityStatus.FEASIBLE,
            reason_code="COMMODITY_MATCH",
            reason=f"Requested {commodity.value} matches the source-derived commodity mapping.",
            actual_value=commodity.value,
            limit_value=", ".join(item.value for item in normalized),
        )
    return FeasibilityCheck(
        check=FeasibilityCheckName.COMMODITY,
        status=FeasibilityStatus.REJECTED,
        reason_code="COMMODITY_MISMATCH",
        reason=(
            f"Requested {commodity.value} does not match the berth's explicit source commodity "
            f"{berth.source_commodity!r}."
        ),
        actual_value=commodity.value,
        limit_value=", ".join(item.value for item in normalized),
    )


def _dimension_check(
    *,
    check_name: FeasibilityCheckName,
    actual: float | None,
    limit: float | None,
) -> FeasibilityCheck:
    label = check_name.value
    if actual is None:
        return FeasibilityCheck(
            check=check_name,
            status=FeasibilityStatus.UNKNOWN,
            reason_code=f"VESSEL_{label}_UNKNOWN",
            reason=f"Vessel {label} is unknown; the constraint cannot be established.",
            actual_value=None,
            limit_value=limit,
        )
    if limit is None:
        return FeasibilityCheck(
            check=check_name,
            status=FeasibilityStatus.UNKNOWN,
            reason_code=f"BERTH_{label}_LIMIT_UNKNOWN",
            reason=f"Berth {label} limit is unknown; the constraint cannot be established.",
            actual_value=actual,
            limit_value=None,
        )
    if actual > limit:
        return FeasibilityCheck(
            check=check_name,
            status=FeasibilityStatus.REJECTED,
            reason_code=f"{label}_EXCEEDS_LIMIT",
            reason=f"Vessel {label} {actual:g} m exceeds the admissible {limit:g} m limit.",
            actual_value=actual,
            limit_value=limit,
        )
    return FeasibilityCheck(
        check=check_name,
        status=FeasibilityStatus.FEASIBLE,
        reason_code=f"{label}_WITHIN_LIMIT",
        reason=f"Vessel {label} {actual:g} m is within the admissible {limit:g} m limit.",
        actual_value=actual,
        limit_value=limit,
    )


def _draft_check(
    berth: BerthReference,
    actual: float | None,
) -> tuple[FeasibilityCheck, tuple[BerthCondition, ...]]:
    limit = berth.max_draft_metres
    if actual is None or limit is None:
        return (
            _dimension_check(
                check_name=FeasibilityCheckName.DRAFT,
                actual=actual,
                limit=limit,
            ),
            (),
        )

    applicable: list[BerthCondition] = []
    for condition in berth.conditions:
        if condition.activation_above_draft_metres is not None:
            if (
                actual > condition.activation_above_draft_metres
                and condition.conditional_max_draft_metres is not None
                and actual <= condition.conditional_max_draft_metres
            ):
                applicable.append(condition)
        elif condition.activation_at_or_above_draft_metres is not None:
            if actual >= condition.activation_at_or_above_draft_metres and (
                condition.conditional_max_draft_metres is None
                or actual <= condition.conditional_max_draft_metres
            ):
                applicable.append(condition)

    if actual > limit and not applicable:
        return (
            FeasibilityCheck(
                check=FeasibilityCheckName.DRAFT,
                status=FeasibilityStatus.REJECTED,
                reason_code="DRAFT_EXCEEDS_LIMIT",
                reason=f"Vessel DRAFT {actual:g} m exceeds the admissible {limit:g} m limit.",
                actual_value=actual,
                limit_value=limit,
            ),
            (),
        )
    if applicable:
        condition_codes = ", ".join(condition.code.value for condition in applicable)
        conditional_limit = max(
            (
                condition.conditional_max_draft_metres or limit
                for condition in applicable
            ),
            default=limit,
        )
        return (
            FeasibilityCheck(
                check=FeasibilityCheckName.DRAFT,
                status=FeasibilityStatus.CONDITIONAL,
                reason_code="DRAFT_REQUIRES_SOURCE_CONDITION",
                reason=(
                    f"Vessel draft {actual:g} m fits only with source condition(s): "
                    f"{condition_codes}. No tide-window calculation is performed."
                ),
                actual_value=actual,
                limit_value=conditional_limit,
            ),
            tuple(applicable),
        )
    return (
        _dimension_check(
            check_name=FeasibilityCheckName.DRAFT,
            actual=actual,
            limit=limit,
        ),
        (),
    )


def assess_vessel_berth(
    request: VesselBerthFeasibilityRequest,
    snapshot: PortReferenceSnapshot,
) -> VesselBerthFeasibilityResult:
    """Evaluate four required checks and aggregate by conservative severity.

    The fixed order is REJECTED > UNKNOWN > CONDITIONAL > FEASIBLE.  No
    vessel dimensions are inferred from vessel class, DWT, or cargo volume.
    """
    if request.reference_id is not None and request.reference_id != snapshot.reference_id:
        raise ReferenceSelectionError(
            f"Requested reference {request.reference_id!r} is not the installed snapshot."
        )
    berth = snapshot.berth(request.berth_id)
    if berth is None:
        raise ReferenceSelectionError(f"Unknown berth identifier: {request.berth_id}")

    draft_check, triggered_conditions = _draft_check(
        berth,
        request.vessel.draft_laden_metres,
    )
    checks = [
        _commodity_check(berth, request.commodity),
        _dimension_check(
            check_name=FeasibilityCheckName.LOA,
            actual=request.vessel.loa_metres,
            limit=berth.max_loa_metres,
        ),
        _dimension_check(
            check_name=FeasibilityCheckName.BEAM,
            actual=request.vessel.beam_metres,
            limit=berth.max_beam_metres,
        ),
        draft_check,
    ]

    operational_conditions = tuple(
        condition for condition in berth.conditions if condition.always_requires_confirmation
    )
    for condition in operational_conditions:
        checks.append(
            FeasibilityCheck(
                check=FeasibilityCheckName.OPERATIONAL_CONDITION,
                status=FeasibilityStatus.CONDITIONAL,
                reason_code=condition.code.value,
                reason=(
                    "Official source requires operational confirmation: "
                    f"{condition.source_text}"
                ),
            )
        )
    all_conditions = tuple(dict.fromkeys((*triggered_conditions, *operational_conditions)))
    overall = aggregate_feasibility_status(checks)
    return VesselBerthFeasibilityResult(
        reference_id=snapshot.reference_id,
        berth_id=berth.berth_id,
        overall_status=overall,
        checks=tuple(checks),
        conditions=all_conditions,
        reasons=tuple(check.reason for check in checks),
        source_provenance=berth.provenance,
    )
