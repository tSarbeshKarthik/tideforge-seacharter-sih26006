"""Common-future evaluation of whole schedules; vessels are selected jointly, not pre-ranked."""

from datetime import timedelta

import numpy as np

from decision.planning_forecasts import ForecastLookup
from decision.planning_identity import planning_hash
from domain.cost_scope import CostComponent as C
from domain.planning_inputs import ProcurementPlanRequest
from domain.planning_results import (
    ContractKind,
    PlanAlternative,
    PlanningAction,
    VesselCandidate,
    VoyagePlan,
)
from optimization.schedule_optimizer import demand_spec
from simulation.generalized_risk import cvar95, risk_metrics
from simulation.joint_scenarios import Array, JointScenarios
from voyage.generalized_economics import calculate_costs


def evaluate_plan(
    r: ProcurementPlanRequest,
    voyages: tuple[VoyagePlan, ...],
    candidates: dict[str, VesselCandidate],
    scenarios: JointScenarios,
    rates: ForecastLookup,
) -> tuple[PlanAlternative | None, tuple[str, ...]]:
    config = r.scenarios
    assert config is not None
    n = config.count
    economic = np.zeros(n)
    waiting = np.zeros(n)
    idle = np.zeros(n)
    delay = np.zeros(n)
    deliveries = []
    economies = []
    forecasts = []
    errors = []
    unresolved: set[str] = set()
    vessel_end: dict[str, Array] = {}
    used = set()
    offers = {o.offer_id: o for o in r.offers}
    now = r.procurement.as_of.date()
    for voyage in voyages:
        c = candidates[voyage.candidate_id]
        unresolved.update(c.blocked_reasons)
        # Aggregate parcel count cannot disqualify a vessel used in a mixed fleet.
        unresolved.discard("PARCEL_VOYAGE_LIMIT")
        current, current_forecast, reason = rates.rate(voyage, now)
        if current_forecast:
            forecasts.append(current_forecast)
        if reason:
            errors.append(reason)
        future = current
        if voyage.price_fixed_fraction < 1:
            future, future_forecast, reason = rates.rate(voyage, voyage.spot_review_date)
            if future_forecast:
                forecasts.append(future_forecast)
            if reason:
                errors.append(reason)
        if current is None or future is None:
            continue
        key = f"{voyage.route.origin_location_id}|{voyage.route.destination_location_id}"
        rate_scenarios = future * scenarios.values(
            "FREIGHT_MULTIPLIER", key, voyage.spot_review_date, 1
        )
        # A review policy is committed now. No scenario-wise argmin of future spot prices.
        fixed = current
        if voyage.contract_offer_id:
            offer = offers[voyage.contract_offer_id]
            if voyage.price_fixed_fraction > 0:
                assert offer.fixed_rate_usd_per_mt is not None
                fixed = offer.fixed_rate_usd_per_mt
            if voyage.price_fixed_fraction < 1:
                assert (
                    offer.floating_multiplier is not None
                    and offer.floating_spread_usd_per_mt is not None
                )
                rate_scenarios = (
                    rate_scenarios * offer.floating_multiplier + offer.floating_spread_usd_per_mt
                )
        price = (
            voyage.price_fixed_fraction * fixed + (1 - voyage.price_fixed_fraction) * rate_scenarios
        )
        if np.any(price <= 0) or not np.all(np.isfinite(price)):
            errors.append("INVALID_SCENARIO_RATE")
            continue
        econ = calculate_costs(
            r, c, voyage, float(price.mean()), first_use=voyage.vessel_id not in used
        )
        if econ.completeness != "COMPLETE":
            errors.extend(econ.unresolved)
            continue
        assert econ.total_usd is not None
        cost = np.full(n, econ.total_usd)
        component_means = dict(econ.component_costs_usd)
        if C.QUOTED_FREIGHT in econ.included:
            cost += (price - price.mean()) * voyage.cargo_mt
        extra_wait = scenarios.values("WAITING_DAYS", key, voyage.loading_date, 0)
        productivity = scenarios.values("PRODUCTIVITY_MULTIPLIER", key, voyage.loading_date, 1)
        v = next(x for x in r.vessels if x.vessel_id == voyage.vessel_id)
        port_days = float(v.loading_days or 0) + float(v.discharge_days or 0)
        extra_port = port_days / productivity - port_days
        extra_delay = scenarios.values(
            "DELAY_DAYS", key, voyage.loading_date, 0
        ) + scenarios.values("DISRUPTION_DAYS", key, voyage.loading_date, 0)
        departure = np.full(n, float(voyage.loading_date.toordinal()))
        previous = vessel_end.get(voyage.vessel_id)
        if previous is not None:
            departure = np.maximum(departure, previous)
        shift = departure - voyage.loading_date.toordinal()
        arrival = voyage.arrival_date.toordinal() + shift + extra_wait + extra_port + extra_delay
        cycle_end = voyage.cycle_end.toordinal() + shift + extra_wait + extra_port + extra_delay
        vessel_end[voyage.vessel_id] = cycle_end
        for line in r.costs:
            if (
                line.vessel_id == voyage.vessel_id
                and line.origin_location_id == voyage.route.origin_location_id
                and line.destination_location_id == voyage.route.destination_location_id
                and line.component in econ.included
                and line.basis == "PER_DAY"
            ):
                duration_delta = (
                    extra_wait
                    if line.component == C.WAITING
                    else extra_wait + extra_port + extra_delay
                )
                adjustment = line.amount_usd * duration_delta
                cost += adjustment
                component_means[line.component.value + "_DURATION_ADJUSTMENT"] = float(
                    adjustment.mean()
                )
        bunker_factor = scenarios.values("BUNKER_MULTIPLIER", key, voyage.loading_date, 1)
        bunker_adjustment = (
            econ.component_costs_usd.get("BUNKER", 0) + econ.component_costs_usd.get("BALLAST", 0)
        ) * (bunker_factor - 1)
        cost += bunker_adjustment
        component_means["BUNKER_SCENARIO_ADJUSTMENT"] = float(bunker_adjustment.mean())
        actual_idle = (
            np.maximum(0, departure - previous)
            if previous is not None
            else np.full(n, voyage.idle_days)
        )
        if "IDLE" in econ.component_costs_usd and v.idle_usd_per_day is not None:
            adjustment = (actual_idle - voyage.idle_days) * v.idle_usd_per_day
            cost += adjustment
            component_means["IDLE_SCENARIO_ADJUSTMENT"] = float(adjustment.mean())
        waiting += voyage.waiting_days + extra_wait
        idle += actual_idle
        delay += np.maximum(0, arrival - voyage.arrival_date.toordinal())
        available = scenarios.values("AVAILABILITY_FRACTION", key, voyage.loading_date, 1)
        delivered = voyage.cargo_mt * (
            voyage.capacity_coverage_fraction + (1 - voyage.capacity_coverage_fraction) * available
        )
        if voyage.contract_offer_id:
            offer = offers[voyage.contract_offer_id]
            within_contract = np.where(arrival <= offer.horizon_end.toordinal(), delivered, 0)
            penalty = (voyage.cargo_mt - within_contract) * float(offer.shortfall_usd_per_mt or 0)
            if np.any(penalty) and C.PENALTIES in econ.included:
                cost += penalty
                component_means["CONTRACT_SHORTFALL"] = float(penalty.mean())
        if not np.all(np.isfinite(cost)) or np.any(cost < 0):
            errors.append("INVALID_SCENARIO_COST")
        economies.append(
            econ.model_copy(
                update={"total_usd": float(cost.mean()), "component_costs_usd": component_means}
            )
        )
        economic += cost
        deliveries.append((arrival, delivered))
        used.add(voyage.vessel_id)
    if errors:
        return None, tuple(sorted(set(errors)))
    if not deliveries:
        return None, ("EMPTY_SCHEDULE",)
    periods, initial, minimum, maximum = demand_spec(r)
    horizon = r.procurement.contract_horizon_end
    final_delivered = sum(
        (np.where(arr <= horizon.toordinal(), q, 0) for arr, q in deliveries), np.zeros(n)
    )
    demand = np.zeros(n)
    late = np.zeros(n)
    storage_violation = np.zeros(n)
    due_map = {p.due_date: p.quantity_mt for p in periods}
    for offset in range((horizon - now).days + 1):
        day = now + timedelta(days=offset)
        previous_demand = demand.copy()
        if day in due_map:
            demand += due_map[day] * scenarios.values("DEMAND_MULTIPLIER", "DEMAND", day, 1)
        received = sum(
            (np.where(arr <= day.toordinal(), q, 0) for arr, q in deliveries), np.zeros(n)
        )
        if maximum is not None:
            storage_violation = np.maximum(
                storage_violation,
                ((initial or 0) + received - previous_demand > maximum + 1e-7).astype(float),
            )
        late += np.maximum(0, demand + (minimum or 0) - (initial or 0) - received)
    shortfall = np.maximum(0, demand + (minimum or 0) - (initial or 0) - final_delivered)
    metrics = risk_metrics(
        economic,
        shortfall,
        late,
        final_delivered,
        waiting,
        idle,
        delay,
        r.policy,
        len(unresolved),
        scenarios.summary.calibration_status == "CALIBRATED_SCENARIOS",
        storage_violation,
    )
    if (
        metrics.storage_violation_probability > r.policy.maximum_storage_violation_probability
        or metrics.shortfall_probability > r.policy.maximum_shortfall_probability
        or metrics.late_delivery_probability > r.policy.maximum_late_probability
    ):
        return None, ("RISK_LIMIT_EXCEEDED",)
    half = n // 2
    half_metrics = risk_metrics(
        economic[:half],
        shortfall[:half],
        late[:half],
        final_delivered[:half],
        waiting[:half],
        idle[:half],
        delay[:half],
        r.policy,
        len(unresolved),
        scenarios.summary.calibration_status == "CALIBRATED_SCENARIOS",
        storage_violation[:half],
    )
    quantity = sum(v.cargo_mt for v in voyages)
    fixation = sum(v.cargo_mt * v.price_fixed_fraction for v in voyages) / quantity
    coverage = sum(v.cargo_mt * v.capacity_coverage_fraction for v in voyages) / quantity
    contracted = sum(v.contract_quantity_mt for v in voyages)
    contract_ids = {v.contract_offer_id for v in voyages if v.contract_offer_id}
    structure: ContractKind = "REPEATED_SPOT"
    if contracted > 0:
        structure = (
            offers[next(iter(contract_ids))].structure
            if contracted == quantity and len(contract_ids) == 1
            else "PARTIAL_COVERAGE"
        )
    action: PlanningAction = (
        "CONTRACT_COVERAGE"
        if contracted
        else "FIX_NOW"
        if fixation == 1
        else "WAIT_TO_REVIEW_DATE"
        if fixation == 0
        else "PARTIAL_FIX"
    )
    return PlanAlternative(
        alternative_id=planning_hash(voyages)[:24],
        action=action,
        contract_structure=structure,
        voyages=voyages,
        price_fixation_fraction=fixation,
        capacity_coverage_fraction=coverage,
        residual_spot_exposure_fraction=1 - contracted / quantity,
        risk=metrics,
        economics=tuple(economies),
        unresolved_reasons=tuple(sorted(unresolved)),
        forecasts=tuple({x.forecast_id: x for x in forecasts}.values()),
        half_sample_objective_usd=half_metrics.objective_usd,
        half_sample_expected_cost_usd=float(economic[: n // 2].mean()),
        half_sample_cvar95_usd=cvar95(economic[: n // 2]),
    ), ()
