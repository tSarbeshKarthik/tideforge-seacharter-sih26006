"""Generic deterministic feasibility for layered authoritative port snapshots."""

from __future__ import annotations

from domain.enums import CommodityType, FeasibilityStatus, VesselSizeClass
from domain.port_operations import (
    AdjacentBerthContext,
    AppliedConstraintSource,
    AuthoritativeBerthReference,
    AuthoritativePortBerthFeasibilityRequest,
    AuthoritativePortBerthFeasibilityResult,
    AuthoritativePortSnapshot,
    MovementPeriod,
    OperationalCondition,
    OperationalConditionType,
    OperationalRestrictionOverlay,
    PortSourceLayer,
)
from domain.port_reference import FeasibilityCheck, FeasibilityCheckName
from feasibility.vessel_berth import ReferenceSelectionError, aggregate_feasibility_status


def _check(
    name: FeasibilityCheckName,
    status: FeasibilityStatus,
    code: str,
    reason: str,
    actual: float | str | None = None,
    limit: float | str | None = None,
) -> FeasibilityCheck:
    return FeasibilityCheck(
        check=name,
        status=status,
        reason_code=code,
        reason=reason,
        actual_value=actual,
        limit_value=limit,
    )


def _effective_limit(
    *,
    field: str,
    berth: AuthoritativeBerthReference,
    overlay: OperationalRestrictionOverlay | None,
    static_title: str,
) -> tuple[float | None, AppliedConstraintSource | None]:
    """Select a current value before a static value, field by field."""
    if overlay is not None:
        current = getattr(overlay.current_limits, field)
        if current is not None:
            return current, AppliedConstraintSource(
                field=field,
                value=current,
                source_layer=PortSourceLayer.CURRENT_OPERATIONAL_RESTRICTION,
                source_title=overlay.provenance.source_name or overlay.overlay_id,
            )
    static = getattr(berth.static_limits, field)
    if static is None:
        return None, None
    return static, AppliedConstraintSource(
        field=field,
        value=static,
        source_layer=PortSourceLayer.STATIC_BERTH_REFERENCE,
        source_title=static_title,
    )


def _commodity_check(
    request: AuthoritativePortBerthFeasibilityRequest,
    snapshot: AuthoritativePortSnapshot,
    berth: AuthoritativeBerthReference,
) -> FeasibilityCheck:
    evidence = tuple(
        item
        for item in snapshot.cargo_evidence
        if item.berth_id == berth.berth_id and item.normalized_commodity == request.commodity
    )
    if evidence:
        return _check(
            FeasibilityCheckName.COMMODITY,
            FeasibilityStatus.FEASIBLE,
            "AUTHORITATIVE_OPERATIONAL_CARGO_EVIDENCE",
            (
                f"Official operational evidence explicitly supports "
                f"{request.commodity.value} at {berth.canonical_name}."
            ),
            request.commodity.value,
            evidence[0].source_cargo_term,
        )
    if request.commodity in berth.normalized_commodities:
        return _check(
            FeasibilityCheckName.COMMODITY,
            FeasibilityStatus.FEASIBLE,
            "STATIC_COMMODITY_MATCH",
            "Requested commodity matches the conservative static source mapping.",
            request.commodity.value,
            ", ".join(item.value for item in berth.normalized_commodities),
        )
    if berth.source_cargo.strip().casefold() == "coal" and request.commodity in {
        CommodityType.COKING_COAL,
        CommodityType.PCI_COAL,
        CommodityType.THERMAL_COAL,
    }:
        return _check(
            FeasibilityCheckName.COMMODITY,
            FeasibilityStatus.UNKNOWN,
            "GENERIC_COAL_SUBTYPE_UNVERIFIED",
            (
                "The static source says only 'Coal'; it does not establish the "
                f"requested {request.commodity.value} subtype."
            ),
            request.commodity.value,
            berth.source_cargo,
        )
    if berth.normalized_commodities or berth.source_cargo.strip().casefold() == "coal":
        supported = (
            ", ".join(item.value for item in berth.normalized_commodities) or berth.source_cargo
        )
        return _check(
            FeasibilityCheckName.COMMODITY,
            FeasibilityStatus.REJECTED,
            "COMMODITY_MISMATCH",
            "Requested commodity conflicts with the source-supported berth cargo.",
            request.commodity.value,
            supported,
        )
    return _check(
        FeasibilityCheckName.COMMODITY,
        FeasibilityStatus.UNKNOWN,
        "COMMODITY_CLASSIFICATION_UNSUPPORTED",
        f"Source cargo {berth.source_cargo!r} has no safe compatibility mapping.",
        request.commodity.value,
        berth.source_cargo,
    )


def _dimension_check(
    name: FeasibilityCheckName,
    actual: float | None,
    limit: float | None,
    *,
    allow_case_by_case_excess: bool = False,
) -> FeasibilityCheck:
    label = name.value
    if actual is None:
        return _check(
            name,
            FeasibilityStatus.UNKNOWN,
            f"VESSEL_{label}_UNKNOWN",
            f"Vessel {label} is unknown; this constraint cannot be established.",
            None,
            limit,
        )
    if limit is None:
        return _check(
            name,
            FeasibilityStatus.UNKNOWN,
            f"BERTH_{label}_LIMIT_UNKNOWN",
            f"Berth {label} limit is unknown; this constraint cannot be established.",
            actual,
            None,
        )
    if actual > limit and allow_case_by_case_excess:
        return _check(
            name,
            FeasibilityStatus.CONDITIONAL,
            "DRAFT_ABOVE_LIMIT_REQUIRES_AUTHORITY_REVIEW",
            (
                f"Vessel draft {actual:g} m exceeds the published {limit:g} m value; "
                "the source permits consideration of higher draft only on a suitable "
                "rising tide, case by case. No higher ceiling is stated."
            ),
            actual,
            limit,
        )
    if actual > limit:
        return _check(
            name,
            FeasibilityStatus.REJECTED,
            f"{label}_EXCEEDS_LIMIT",
            f"Vessel {label} {actual:g} m exceeds the published {limit:g} m limit.",
            actual,
            limit,
        )
    return _check(
        name,
        FeasibilityStatus.FEASIBLE,
        f"{label}_WITHIN_LIMIT",
        f"Vessel {label} {actual:g} m is within the published {limit:g} m limit.",
        actual,
        limit,
    )


def _confirmation_check(
    *,
    name: FeasibilityCheckName,
    condition: OperationalCondition,
    confirmed: bool | None,
    prefix: str,
) -> FeasibilityCheck:
    if confirmed is None:
        return _check(
            name,
            FeasibilityStatus.UNKNOWN,
            f"{prefix}_CONFIRMATION_UNKNOWN",
            f"Required operational context is unavailable: {condition.source_text}",
        )
    if not confirmed:
        return _check(
            name,
            FeasibilityStatus.REJECTED,
            f"{prefix}_NOT_CONFIRMED",
            f"Required operational condition is not confirmed: {condition.source_text}",
        )
    return _check(
        name,
        FeasibilityStatus.CONDITIONAL,
        f"{prefix}_REPORTED_CONFIRMED",
        (
            "Caller reports the operational condition is arranged; final authority "
            f"confirmation remains required: {condition.source_text}"
        ),
    )


def _pilotage_checks(
    request: AuthoritativePortBerthFeasibilityRequest,
    conditions: tuple[OperationalCondition, ...],
) -> list[FeasibilityCheck]:
    checks: list[FeasibilityCheck] = []
    vessel = request.vessel
    context = request.operational_context
    for condition in conditions:
        if condition.condition_type == OperationalConditionType.TWO_PILOTS:
            loa_triggered = (
                vessel.loa_metres is not None
                and condition.loa_trigger_above_metres is not None
                and vessel.loa_metres > condition.loa_trigger_above_metres
            )
            beam_triggered = (
                vessel.beam_metres is not None
                and condition.beam_trigger_above_metres is not None
                and vessel.beam_metres > condition.beam_trigger_above_metres
            )
            if loa_triggered or beam_triggered:
                checks.append(
                    _confirmation_check(
                        name=FeasibilityCheckName.PILOTAGE,
                        condition=condition,
                        confirmed=context.two_pilots_confirmed,
                        prefix="TWO_PILOTS",
                    )
                )
            elif vessel.loa_metres is None or vessel.beam_metres is None:
                checks.append(
                    _check(
                        FeasibilityCheckName.PILOTAGE,
                        FeasibilityStatus.UNKNOWN,
                        "PILOTAGE_TRIGGER_DIMENSIONS_UNKNOWN",
                        "LOA or beam is unknown, so the two-pilot trigger cannot be excluded.",
                    )
                )
            else:
                checks.append(
                    _check(
                        FeasibilityCheckName.PILOTAGE,
                        FeasibilityStatus.FEASIBLE,
                        "TWO_PILOT_DIMENSION_TRIGGER_NOT_MET",
                        "Known vessel LOA and beam do not trigger the published two-pilot rule.",
                    )
                )
        elif condition.condition_type == OperationalConditionType.NIGHT_TWO_PILOTS:
            if context.movement_period is None:
                checks.append(
                    _check(
                        FeasibilityCheckName.PILOTAGE,
                        FeasibilityStatus.UNKNOWN,
                        "MOVEMENT_PERIOD_UNKNOWN",
                        (
                            "Movement period is unknown, so the night pilotage rule "
                            "cannot be resolved."
                        ),
                    )
                )
            elif context.movement_period != MovementPeriod.NIGHT:
                checks.append(
                    _check(
                        FeasibilityCheckName.PILOTAGE,
                        FeasibilityStatus.FEASIBLE,
                        "NIGHT_PILOTAGE_RULE_NOT_APPLICABLE",
                        (
                            "Caller reports a daytime movement; the source's night "
                            "rule is not applicable."
                        ),
                    )
                )
            elif vessel.deadweight_tonnes is None:
                checks.append(
                    _check(
                        FeasibilityCheckName.PILOTAGE,
                        FeasibilityStatus.UNKNOWN,
                        "DWT_UNKNOWN_FOR_NIGHT_PILOTAGE",
                        "Vessel DWT is unknown, so the night two-pilot trigger cannot be resolved.",
                    )
                )
            elif (
                condition.dwt_trigger_above_tonnes is not None
                and vessel.deadweight_tonnes > condition.dwt_trigger_above_tonnes
            ):
                checks.append(
                    _confirmation_check(
                        name=FeasibilityCheckName.PILOTAGE,
                        condition=condition,
                        confirmed=context.two_pilots_confirmed,
                        prefix="NIGHT_TWO_PILOTS",
                    )
                )
            else:
                checks.append(
                    _check(
                        FeasibilityCheckName.PILOTAGE,
                        FeasibilityStatus.FEASIBLE,
                        "NIGHT_DWT_TRIGGER_NOT_MET",
                        "Known vessel DWT does not trigger the published night two-pilot rule.",
                        vessel.deadweight_tonnes,
                        condition.dwt_trigger_above_tonnes,
                    )
                )
    return checks


def _adjacent_context(
    condition: OperationalCondition,
    request: AuthoritativePortBerthFeasibilityRequest,
) -> AdjacentBerthContext | None:
    code = condition.adjacent_berth_code
    return next(
        (
            item
            for item in request.operational_context.adjacent_berths
            if code is not None and item.berth_code.casefold() == code.casefold()
        ),
        None,
    )


def _adjacent_checks(
    request: AuthoritativePortBerthFeasibilityRequest,
    conditions: tuple[OperationalCondition, ...],
) -> list[FeasibilityCheck]:
    checks: list[FeasibilityCheck] = []
    for condition in conditions:
        if condition.condition_type not in {
            OperationalConditionType.ADJACENT_BERTH_CLEARANCE,
            OperationalConditionType.ADJACENT_CAPESIZE_LOA,
        }:
            continue
        adjacent = _adjacent_context(condition, request)
        if adjacent is None:
            checks.append(
                _check(
                    FeasibilityCheckName.ADJACENT_BERTH,
                    FeasibilityStatus.UNKNOWN,
                    "ADJACENT_BERTH_CONTEXT_UNKNOWN",
                    f"State of adjacent berth {condition.adjacent_berth_code} is unavailable.",
                )
            )
            continue
        if not adjacent.occupied:
            checks.append(
                _check(
                    FeasibilityCheckName.ADJACENT_BERTH,
                    FeasibilityStatus.FEASIBLE,
                    "ADJACENT_BERTH_REPORTED_VACANT",
                    f"Caller reports adjacent berth {adjacent.berth_code} is vacant.",
                )
            )
            continue
        if condition.condition_type == OperationalConditionType.ADJACENT_BERTH_CLEARANCE:
            required = condition.minimum_clearance_metres
            if adjacent.clearance_metres is None or required is None:
                checks.append(
                    _check(
                        FeasibilityCheckName.ADJACENT_BERTH,
                        FeasibilityStatus.UNKNOWN,
                        "ADJACENT_CLEARANCE_UNKNOWN",
                        "Adjacent berth is occupied but vessel-stern clearance is unknown.",
                        adjacent.clearance_metres,
                        required,
                    )
                )
            elif adjacent.clearance_metres < required:
                checks.append(
                    _check(
                        FeasibilityCheckName.ADJACENT_BERTH,
                        FeasibilityStatus.REJECTED,
                        "ADJACENT_CLEARANCE_BELOW_MINIMUM",
                        "Reported adjacent-vessel clearance is below the published minimum.",
                        adjacent.clearance_metres,
                        required,
                    )
                )
            else:
                checks.append(
                    _check(
                        FeasibilityCheckName.ADJACENT_BERTH,
                        FeasibilityStatus.FEASIBLE,
                        "ADJACENT_CLEARANCE_WITHIN_LIMIT",
                        "Reported adjacent-vessel clearance meets the published minimum.",
                        adjacent.clearance_metres,
                        required,
                    )
                )
            continue

        capesize_limit = condition.capesize_adjacent_max_loa_metres
        current_is_capesize = request.vessel.size_class == VesselSizeClass.CAPESIZE
        adjacent_is_capesize = adjacent.vessel_size_class == VesselSizeClass.CAPESIZE
        if adjacent.vessel_size_class is None:
            checks.append(
                _check(
                    FeasibilityCheckName.ADJACENT_BERTH,
                    FeasibilityStatus.UNKNOWN,
                    "ADJACENT_VESSEL_CLASS_UNKNOWN",
                    "Adjacent berth is occupied but its vessel class is unknown.",
                )
            )
        elif current_is_capesize:
            if adjacent.vessel_loa_metres is None or capesize_limit is None:
                checks.append(
                    _check(
                        FeasibilityCheckName.ADJACENT_BERTH,
                        FeasibilityStatus.UNKNOWN,
                        "ADJACENT_LOA_UNKNOWN_FOR_CAPESIZE_RULE",
                        "Current vessel is Capesize but adjacent vessel LOA is unknown.",
                    )
                )
            else:
                checks.append(
                    _dimension_check(
                        FeasibilityCheckName.ADJACENT_BERTH,
                        adjacent.vessel_loa_metres,
                        capesize_limit,
                    )
                )
        elif adjacent_is_capesize:
            checks.append(
                _dimension_check(
                    FeasibilityCheckName.ADJACENT_BERTH,
                    request.vessel.loa_metres,
                    capesize_limit,
                )
            )
        else:
            checks.append(
                _check(
                    FeasibilityCheckName.ADJACENT_BERTH,
                    FeasibilityStatus.FEASIBLE,
                    "CAPESIZE_INTERACTION_NOT_APPLICABLE",
                    "Neither reported vessel is Capesize, so the reciprocal LOA rule is inactive.",
                )
            )
    return checks


def assess_authoritative_port_berth(
    request: AuthoritativePortBerthFeasibilityRequest,
    snapshot: AuthoritativePortSnapshot,
) -> AuthoritativePortBerthFeasibilityResult:
    """Evaluate source-supported berth constraints without inferred vessel facts."""
    if request.port_id != snapshot.port.port_id:
        raise ReferenceSelectionError(f"Unknown port identifier: {request.port_id}")
    if request.reference_id is not None and request.reference_id != snapshot.reference_id:
        raise ReferenceSelectionError(
            f"Requested reference {request.reference_id!r} is not the installed snapshot."
        )
    berth = snapshot.berth(request.berth_id)
    if berth is None:
        raise ReferenceSelectionError(f"Unknown berth identifier: {request.berth_id}")
    overlay = snapshot.overlay(berth.berth_id)
    conditions = overlay.conditions if overlay is not None else ()

    applied: list[AppliedConstraintSource] = []

    def limit(field: str) -> float | None:
        value, source = _effective_limit(
            field=field,
            berth=berth,
            overlay=overlay,
            static_title=snapshot.static_source.source_title,
        )
        if source is not None:
            applied.append(source)
        return value

    loa_limit = limit("max_loa_metres")
    beam_limit = limit("max_beam_metres")
    draft_limit = limit("max_draft_metres")
    higher_draft_condition = any(
        item.condition_type == OperationalConditionType.CASE_BY_CASE_HIGHER_DRAFT
        for item in conditions
    )
    checks = [
        _commodity_check(request, snapshot, berth),
        _dimension_check(
            FeasibilityCheckName.LOA,
            request.vessel.loa_metres,
            loa_limit,
        ),
        _dimension_check(
            FeasibilityCheckName.BEAM,
            request.vessel.beam_metres,
            beam_limit,
        ),
        _dimension_check(
            FeasibilityCheckName.DRAFT,
            request.vessel.draft_laden_metres,
            draft_limit,
            allow_case_by_case_excess=higher_draft_condition,
        ),
    ]

    if overlay is not None and overlay.current_limits.reference_dwt_tonnes is not None:
        dwt_reference = overlay.current_limits.reference_dwt_tonnes
        if request.vessel.deadweight_tonnes is None:
            checks.append(
                _check(
                    FeasibilityCheckName.DWT_REFERENCE,
                    FeasibilityStatus.UNKNOWN,
                    "VESSEL_DWT_UNKNOWN",
                    (
                        "Vessel DWT is unknown; the published configuration "
                        "reference cannot be compared."
                    ),
                    None,
                    dwt_reference,
                )
            )
        elif overlay.current_limits.is_hard_max_dwt:
            checks.append(
                _dimension_check(
                    FeasibilityCheckName.DWT_REFERENCE,
                    request.vessel.deadweight_tonnes,
                    dwt_reference,
                )
            )
        else:
            checks.append(
                _check(
                    FeasibilityCheckName.DWT_REFERENCE,
                    FeasibilityStatus.CONDITIONAL,
                    "DWT_CONFIGURATION_REFERENCE_NOT_HARD_MAXIMUM",
                    (
                        "The source names a DWT configuration but does not establish it "
                        "as a universal hard maximum; port-authority confirmation is required."
                    ),
                    request.vessel.deadweight_tonnes,
                    dwt_reference,
                )
            )

    tide_condition = next(
        (
            item
            for item in conditions
            if item.condition_type == OperationalConditionType.TIDE_REQUIREMENT
        ),
        None,
    )
    if tide_condition is not None:
        checks.append(
            _confirmation_check(
                name=FeasibilityCheckName.TIDE,
                condition=tide_condition,
                confirmed=request.operational_context.tide_requirement_confirmed,
                prefix="TIDE_REQUIREMENT",
            )
        )
    checks.extend(_pilotage_checks(request, conditions))
    checks.extend(_adjacent_checks(request, conditions))

    overall = aggregate_feasibility_status(checks)
    return AuthoritativePortBerthFeasibilityResult(
        reference_id=snapshot.reference_id,
        port_id=snapshot.port.port_id,
        berth_id=berth.berth_id,
        overall_status=overall,
        checks=tuple(checks),
        conditions=conditions,
        applied_constraints=tuple(applied),
        reasons=tuple(item.reason for item in checks),
        source_provenance=(overlay.provenance if overlay is not None else berth.provenance),
    )
