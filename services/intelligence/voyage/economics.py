"""Deterministic, transparent voyage timeline and cost calculation."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from domain.enums import FeasibilityStatus, ProvenanceQuality
from domain.voyage_economics import (
    CostCategory,
    CostCoverageStatus,
    CostDirection,
    CostSectionType,
    DeliveredTonnageBasis,
    DistanceBasis,
    EconomicsCompletenessStatus,
    FuelActivity,
    FuelConsumptionRate,
    FuelCostLine,
    FuelOperatingMode,
    HireDaysMethod,
    TimelineCalculationLine,
    TimelineComponent,
    VoyageCharterStructure,
    VoyageCostLine,
    VoyageEconomicsRequest,
    VoyageEconomicsResult,
    VoyageTimeline,
)

HOURS_PER_DAY = Decimal("24")
REQUIRED_COST_SECTIONS = tuple(CostSectionType)


def _days_from_hours(hours: Decimal) -> Decimal:
    return hours / HOURS_PER_DAY


def _timeline(request: VoyageEconomicsRequest) -> tuple[VoyageTimeline, list[str]]:
    missing: list[str] = []
    lineage: list[TimelineCalculationLine] = []
    ballast = (
        request.ballast_leg.distance.nautical_miles
        / request.ballast_leg.speed.knots
        / HOURS_PER_DAY
        if request.ballast_leg is not None
        else None
    )
    laden = (
        request.laden_leg.distance.nautical_miles
        / request.laden_leg.speed.knots
        / HOURS_PER_DAY
    )
    if ballast is not None and request.ballast_leg is not None:
        lineage.append(
            TimelineCalculationLine(
                component=TimelineComponent.BALLAST_SEA,
                duration_days=ballast,
                calculation_method=(
                    "nautical_miles "
                    f"({request.ballast_leg.distance.basis.value}) / knots / 24"
                ),
                input_references=(
                    request.ballast_leg.distance.input_reference,
                    request.ballast_leg.speed.input_reference,
                ),
            )
        )
    lineage.append(
        TimelineCalculationLine(
            component=TimelineComponent.LADEN_SEA,
            duration_days=laden,
            calculation_method=(
                f"nautical_miles ({request.laden_leg.distance.basis.value}) / knots / 24"
            ),
            input_references=(
                request.laden_leg.distance.input_reference,
                request.laden_leg.speed.input_reference,
            ),
        )
    )
    loading = None
    if request.loading_rate is None:
        missing.append("loading_rate")
    else:
        loading = (
            request.parcel_tonnage_mt
            / request.loading_rate.metric_tonnes_per_hour
            / HOURS_PER_DAY
        )
        lineage.append(
            TimelineCalculationLine(
                component=TimelineComponent.LOADING,
                duration_days=loading,
                calculation_method="parcel_tonnage_mt / loading_mt_per_hour / 24",
                input_references=(request.loading_rate.input_reference,),
            )
        )
    discharge = None
    if request.discharge_rate is None:
        missing.append("discharge_rate")
    else:
        discharge = (
            request.parcel_tonnage_mt
            / request.discharge_rate.metric_tonnes_per_hour
            / HOURS_PER_DAY
        )
        lineage.append(
            TimelineCalculationLine(
                component=TimelineComponent.DISCHARGE,
                duration_days=discharge,
                calculation_method="parcel_tonnage_mt / discharge_mt_per_hour / 24",
                input_references=(request.discharge_rate.input_reference,),
            )
        )

    waits: list[Decimal | None] = []
    for name, component, item in (
        ("loading_wait", TimelineComponent.LOADING_WAIT, request.loading_wait),
        ("discharge_wait", TimelineComponent.DISCHARGE_WAIT, request.discharge_wait),
        ("other_port_wait", TimelineComponent.OTHER_PORT_WAIT, request.other_port_wait),
    ):
        if item is None:
            missing.append(name)
            waits.append(None)
        else:
            duration = _days_from_hours(item.hours)
            waits.append(duration)
            lineage.append(
                TimelineCalculationLine(
                    component=component,
                    duration_days=duration,
                    calculation_method="explicit_hours / 24",
                    input_references=(item.input_reference,),
                )
            )
    loading_wait, discharge_wait, other_wait = waits

    components = [laden, loading, discharge, loading_wait, discharge_wait, other_wait]
    if ballast is not None:
        components.append(ballast)
    total = None
    if all(item is not None for item in components):
        total = sum((item for item in components if item is not None), Decimal(0))
        lineage.append(
            TimelineCalculationLine(
                component=TimelineComponent.TOTAL_VOYAGE,
                duration_days=total,
                calculation_method="sum of all applicable known timeline components",
                input_references=tuple(
                    reference
                    for item in lineage
                    for reference in item.input_references
                ),
            )
        )
    return (
        VoyageTimeline(
            ballast_sea_days=ballast,
            laden_sea_days=laden,
            loading_days=loading,
            discharge_days=discharge,
            loading_wait_days=loading_wait,
            discharge_wait_days=discharge_wait,
            other_port_wait_days=other_wait,
            total_voyage_days=total,
            calculation_lineage=tuple(lineage),
        ),
        missing,
    )


def _aggregate_feasibility(
    request: VoyageEconomicsRequest,
) -> tuple[FeasibilityStatus, tuple[str, ...]]:
    statuses = {item.status for item in request.feasibility_assessments}
    if FeasibilityStatus.REJECTED in statuses:
        aggregate = FeasibilityStatus.REJECTED
    elif FeasibilityStatus.UNKNOWN in statuses:
        aggregate = FeasibilityStatus.UNKNOWN
    elif FeasibilityStatus.CONDITIONAL in statuses:
        aggregate = FeasibilityStatus.CONDITIONAL
    else:
        aggregate = FeasibilityStatus.FEASIBLE
    warnings = tuple(
        f"{item.location_id}: {item.status.value}: {note}"
        for item in request.feasibility_assessments
        if item.status != FeasibilityStatus.FEASIBLE
        for note in (item.notes or ("No further feasibility detail supplied.",))
    )
    return aggregate, warnings


def _activity_durations(
    timeline: VoyageTimeline,
) -> tuple[tuple[FuelActivity, FuelOperatingMode, Decimal | None], ...]:
    return (
        (FuelActivity.BALLAST_SEA, FuelOperatingMode.BALLAST_SAILING, timeline.ballast_sea_days),
        (FuelActivity.LADEN_SEA, FuelOperatingMode.LADEN_SAILING, timeline.laden_sea_days),
        (FuelActivity.LOADING, FuelOperatingMode.PORT_WORKING, timeline.loading_days),
        (FuelActivity.DISCHARGING, FuelOperatingMode.PORT_WORKING, timeline.discharge_days),
        (FuelActivity.LOADING_WAIT, FuelOperatingMode.PORT_IDLE, timeline.loading_wait_days),
        (
            FuelActivity.DISCHARGE_WAIT,
            FuelOperatingMode.PORT_IDLE,
            timeline.discharge_wait_days,
        ),
        (FuelActivity.OTHER_PORT_WAIT, FuelOperatingMode.PORT_IDLE, timeline.other_port_wait_days),
    )


def _bunker_category(activity: FuelActivity) -> CostCategory:
    if activity == FuelActivity.BALLAST_SEA:
        return CostCategory.BALLAST_BUNKER
    if activity == FuelActivity.LADEN_SEA:
        return CostCategory.LADEN_BUNKER
    if activity in (FuelActivity.LOADING, FuelActivity.DISCHARGING):
        return CostCategory.PORT_WORKING_BUNKER
    return CostCategory.WAITING_BUNKER


def _fuel_lines(
    request: VoyageEconomicsRequest,
    timeline: VoyageTimeline,
) -> tuple[list[FuelCostLine], list[VoyageCostLine], list[str]]:
    missing: list[str] = []
    fuel_breakdown: list[FuelCostLine] = []
    cost_lines: list[VoyageCostLine] = []
    if request.fuel_consumption is None:
        return fuel_breakdown, cost_lines, ["fuel_consumption_profile"]
    if not request.fuel_consumption.is_complete_for_vessel:
        missing.append("fuel_consumption_profile_completeness")

    rates_by_mode: dict[FuelOperatingMode, list[FuelConsumptionRate]] = defaultdict(list)
    for rate in request.fuel_consumption.rates:
        rates_by_mode[rate.operating_mode].append(rate)
    prices = {item.fuel_key: item for item in request.bunker_prices}

    for activity, mode, duration in _activity_durations(timeline):
        if duration is None or duration == 0:
            continue
        rates = rates_by_mode.get(mode, [])
        if not rates:
            missing.append(f"fuel_consumption_rate:{mode.value}")
            continue
        for rate in rates:
            price = prices.get(rate.fuel_key)
            fuel_label = rate.other_fuel_name or rate.fuel_type.value
            if price is None:
                missing.append(f"bunker_price:{fuel_label}")
                continue
            quantity = duration * rate.metric_tonnes_per_day
            cost = quantity * price.amount_per_metric_tonne
            refs = (rate.input_reference, price.input_reference)
            fuel_breakdown.append(
                FuelCostLine(
                    activity=activity,
                    operating_mode=mode,
                    fuel_type=rate.fuel_type,
                    other_fuel_name=rate.other_fuel_name,
                    duration_days=duration,
                    consumption_rate_mt_per_day=rate.metric_tonnes_per_day,
                    quantity_metric_tonnes=quantity,
                    bunker_price_per_metric_tonne=price.amount_per_metric_tonne,
                    cost_amount=cost,
                    currency=request.currency,
                    input_references=refs,
                )
            )
            cost_lines.append(
                VoyageCostLine(
                    cost_line_id=f"FUEL-{activity.value}-{fuel_label}",
                    category=_bunker_category(activity),
                    description=f"{activity.value} {fuel_label} consumption",
                    amount=cost,
                    currency=request.currency,
                    direction=CostDirection.CHARGE,
                    calculation_method=(
                        "duration_days * consumption_mt_per_day * bunker_price_per_mt"
                    ),
                    input_references=refs,
                    provenance=(rate.provenance, price.provenance),
                )
            )
    return fuel_breakdown, cost_lines, missing


def _hire_line(
    request: VoyageEconomicsRequest,
    timeline: VoyageTimeline,
) -> tuple[VoyageCostLine | None, list[str]]:
    if request.charter_structure != VoyageCharterStructure.TIME_CHARTER:
        return None, []
    hire = request.time_charter_hire
    if hire is None:
        return None, ["time_charter_hire"]
    days: Decimal | None
    if hire.days_method == HireDaysMethod.EXPLICIT_CONTRACT_PERIOD:
        days = hire.explicit_applicable_days
    elif timeline.total_voyage_days is None:
        days = None
    elif hire.days_method == HireDaysMethod.DERIVED_TOTAL_VOYAGE:
        days = timeline.total_voyage_days
    else:
        days = timeline.total_voyage_days - (timeline.ballast_sea_days or Decimal(0))
    if days is None:
        return None, ["applicable_charter_days"]
    return (
        VoyageCostLine(
            cost_line_id="TIME-CHARTER-HIRE",
            category=CostCategory.HIRE,
            description="Explicit time-charter hire",
            amount=hire.amount_per_day * days,
            currency=request.currency,
            direction=CostDirection.CHARGE,
            calculation_method=f"daily_hire * applicable_days ({hire.days_method.value})",
            input_references=(hire.input_reference,),
            provenance=(hire.provenance,),
        ),
        [],
    )


def _external_cost_lines(
    request: VoyageEconomicsRequest,
) -> tuple[list[VoyageCostLine], list[str]]:
    lines: list[VoyageCostLine] = []
    missing: list[str] = []
    sections = {item.section_type: item for item in request.cost_sections}
    for section_type in REQUIRED_COST_SECTIONS:
        section = sections.get(section_type)
        if section is None:
            missing.append(f"cost_section:{section_type.value}")
            continue
        if section.coverage_status != CostCoverageStatus.COMPLETE:
            missing.append(f"cost_section_complete:{section_type.value}")
        for item in section.lines:
            lines.append(
                VoyageCostLine(
                    cost_line_id=item.cost_id,
                    category=item.category,
                    description=item.description,
                    amount=item.amount,
                    currency=item.currency,
                    direction=item.direction,
                    calculation_method=item.calculation_method,
                    input_references=item.input_references,
                    provenance=(item.provenance,),
                )
            )
    return lines, missing


def _provenance_gaps(request: VoyageEconomicsRequest) -> tuple[list[str], list[str]]:
    missing: list[str] = []
    warnings: list[str] = []
    for assumption in request.assumptions:
        if assumption.provenance.quality_class == ProvenanceQuality.UNKNOWN:
            missing.append(f"assumption_provenance:{assumption.assumption_id}")
        if assumption.provenance.is_synthetic:
            warnings.append(f"Synthetic assumption retained: {assumption.assumption_id}")
    for reference, provenance in request.referenced_provenance():
        if provenance.quality_class == ProvenanceQuality.UNKNOWN:
            missing.append(f"datum_provenance:{reference}")
        if provenance.is_synthetic:
            warnings.append(f"Synthetic datum retained: {reference}")
    for leg_name, distance in (
        ("laden", request.laden_leg.distance),
        ("ballast", request.ballast_leg.distance if request.ballast_leg else None),
    ):
        if distance is None:
            continue
        if distance.basis != DistanceBasis.MARITIME_ROUTE:
            warnings.append(f"{leg_name} distance uses {distance.basis.value}.")
    return list(set(missing)), warnings


def calculate_voyage_economics(request: VoyageEconomicsRequest) -> VoyageEconomicsResult:
    """Calculate only from validated request data; no lookup or inference occurs."""
    timeline, timeline_missing = _timeline(request)
    feasibility, feasibility_warnings = _aggregate_feasibility(request)
    fuel_breakdown, fuel_costs, fuel_missing = _fuel_lines(request, timeline)
    hire_cost, hire_missing = _hire_line(request, timeline)
    external_costs, external_missing = _external_cost_lines(request)
    provenance_missing, warnings = _provenance_gaps(request)

    missing = set(
        timeline_missing
        + fuel_missing
        + hire_missing
        + external_missing
        + provenance_missing
    )
    if request.charter_structure == VoyageCharterStructure.UNKNOWN:
        missing.add("charter_structure")
    if (
        request.charter_structure == VoyageCharterStructure.CONTRACT_OF_AFFREIGHTMENT
        and request.coa_context is None
    ):
        missing.add("coa_context")

    cost_lines = fuel_costs + external_costs
    if hire_cost is not None:
        cost_lines.append(hire_cost)
    subtotal = sum(
        (
            item.amount if item.direction == CostDirection.CHARGE else -item.amount
            for item in cost_lines
        ),
        Decimal(0),
    )
    if subtotal < 0:
        missing.add("non_negative_total_cost")

    if feasibility == FeasibilityStatus.REJECTED or subtotal < 0:
        completeness = EconomicsCompletenessStatus.UNRESOLVED
    elif missing:
        completeness = (
            EconomicsCompletenessStatus.PARTIAL
            if cost_lines
            else EconomicsCompletenessStatus.UNRESOLVED
        )
    else:
        completeness = EconomicsCompletenessStatus.COMPLETE

    delivered_tonnage = (
        request.parcel_tonnage_mt
        if request.delivered_tonnage_basis == DeliveredTonnageBasis.PARCEL_TONNAGE
        else request.explicit_delivered_tonnage_mt
    )
    if delivered_tonnage is None:  # guarded by the request contract
        raise ValueError("Delivered tonnage is unresolved.")
    total = subtotal if completeness == EconomicsCompletenessStatus.COMPLETE else None
    per_tonne = total / delivered_tonnage if total is not None else None
    return VoyageEconomicsResult(
        voyage_id=request.voyage_id,
        voyage_reference=request.voyage_reference,
        calculated_at=request.calculation_as_of,
        feasibility_status=feasibility,
        feasibility_warnings=feasibility_warnings + tuple(warnings),
        executable=(
            feasibility == FeasibilityStatus.FEASIBLE
            and completeness == EconomicsCompletenessStatus.COMPLETE
            and not request.provenance.is_synthetic
            and not any(item.provenance.is_synthetic for item in request.assumptions)
            and not any(
                provenance.is_synthetic
                for _, provenance in request.referenced_provenance()
            )
        ),
        timeline=timeline,
        fuel_breakdown=tuple(fuel_breakdown),
        cost_lines=tuple(cost_lines),
        known_cost_subtotal=subtotal,
        total_voyage_cost=total,
        implied_voyage_economic_cost_per_delivered_tonne=per_tonne,
        delivered_tonnage_mt=delivered_tonnage,
        delivered_tonnage_basis=request.delivered_tonnage_basis,
        completeness_status=completeness,
        missing_inputs=tuple(sorted(missing)),
        assumptions=request.assumptions,
        quoted_market_freight=request.quoted_market_freight,
        provenance=request.provenance,
    )
