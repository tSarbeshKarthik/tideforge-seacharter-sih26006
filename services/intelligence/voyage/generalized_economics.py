"""Cost partition aware economics; no class-derived consumption or double counting."""

from domain.cost_scope import CostComponent as C
from domain.cost_scope import CostTreatment as T
from domain.planning_inputs import ProcurementPlanRequest
from domain.planning_results import EconomicsResult, VesselCandidate, VoyagePlan


def calculate_costs(
    r: ProcurementPlanRequest,
    c: VesselCandidate,
    voyage: VoyagePlan,
    freight_rate: float | None,
    *,
    first_use: bool,
) -> EconomicsResult:
    scope = r.procurement.commercial_basis.cost_scope
    included: list[C] = []
    excluded: list[C] = []
    embedded: list[C] = []
    assumed: list[C] = []
    unresolved: list[str] = []
    values: dict[str, float] = {}
    lines = [
        x
        for x in r.costs
        if x.vessel_id == voyage.vessel_id
        and x.origin_location_id == voyage.route.origin_location_id
        and x.destination_location_id == voyage.route.destination_location_id
    ]
    vessel = next(v for v in r.vessels if v.vessel_id == voyage.vessel_id)
    for allocation in scope.allocations:
        component, treatment = allocation.component, allocation.treatment
        if treatment == T.UNKNOWN or not allocation.evidence_reference:
            unresolved.append("COST_SCOPE_" + component.value)
            continue
        matches = [x for x in lines if x.component == component]
        if treatment == T.EXCLUDED:
            excluded.append(component)
            if matches:
                unresolved.append("EXCLUDED_COST_SUPPLIED_" + component.value)
            continue
        if treatment == T.INCLUDED_IN_FREIGHT:
            embedded.append(component)
            if matches:
                unresolved.append("DOUBLE_COUNT_" + component.value)
            continue
        included.append(component)
        if component == C.QUOTED_FREIGHT:
            if matches or freight_rate is None:
                unresolved.append("FREIGHT_FORECAST_REQUIRED_OR_DUPLICATE")
            else:
                values[component.value] = freight_rate * voyage.cargo_mt
        elif component == C.BALLAST and not matches:
            initial = c.positioning.ballast_cost_usd if first_use else 0.0
            returning = vessel.return_ballast_cost_usd if vessel.return_cycle_days else 0.0
            cost = initial + returning if initial is not None and returning is not None else None
            if cost is None:
                unresolved.append("BALLAST_COST_REQUIRED")
            else:
                values[component.value] = cost
                if vessel.position and vessel.position.evidence.assumption:
                    assumed.append(component)
        elif len(matches) != 1 or not matches[0].evidence.usable(r.procurement):
            unresolved.append("COST_INPUT_REQUIRED_" + component.value)
        else:
            line = matches[0]
            if line.basis == "PER_DAY":
                duration = (
                    voyage.waiting_days
                    if component == C.WAITING
                    else (vessel.return_cycle_days or c.turnaround_days)
                )
                if duration is None:
                    unresolved.append("COST_DURATION_REQUIRED_" + component.value)
                    continue
            else:
                duration = voyage.cargo_mt if line.basis == "PER_MT" else 1.0
            if component == C.HIRE and line.basis == "PER_DAY" and first_use:
                duration += c.positioning.ballast_days or 0.0
            values[component.value] = line.amount_usd * duration
            if line.evidence.assumption:
                assumed.append(component)
    # Idle economics belong to separately-accounted HIRE only; never add owner costs to freight.
    hire = next(a.treatment for a in scope.allocations if a.component == C.HIRE)
    if hire == T.SEPARATE and voyage.idle_days > 0:
        if vessel.idle_usd_per_day is None:
            unresolved.append("IDLE_COST_REQUIRED")
        else:
            values["IDLE"] = voyage.idle_days * vessel.idle_usd_per_day
    return EconomicsResult(
        completeness="INCOMPLETE" if unresolved else "COMPLETE",
        total_usd=None if unresolved else sum(values.values()),
        included=tuple(included),
        excluded=tuple(excluded),
        embedded_in_freight=tuple(embedded),
        assumed=tuple(assumed),
        unresolved=tuple(unresolved),
        component_costs_usd=values,
    )
