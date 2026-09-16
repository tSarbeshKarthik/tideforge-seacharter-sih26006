"""Economic cost and monetized loss are separate distributions; no v1 changes."""

import numpy as np

from domain.planning_inputs import PlanningPolicy
from domain.planning_results import RiskMetrics
from simulation.joint_scenarios import Array


def cvar95(values: Array) -> float:
    """Exact empirical worst 5% mean, with fractional boundary mass for arbitrary N."""
    descending = np.sort(values)[::-1]
    mass = len(values) * 0.05
    whole = int(mass)
    fraction = mass - whole
    total = float(descending[:whole].sum())
    if fraction > 0:
        total += fraction * float(descending[whole])
    return total / mass


def risk_metrics(
    cost: Array,
    shortfall: Array,
    late_tonne_days: Array,
    delivered: Array,
    waiting: Array,
    idle: Array,
    delay: Array,
    policy: PlanningPolicy,
    unresolved_count: int,
    calibrated: bool,
    storage_violations: Array,
) -> RiskMetrics:
    mean, tail = float(cost.mean()), cvar95(cost)
    loss = None
    if policy.shortage_usd_per_mt is not None and policy.late_usd_per_mt_day is not None:
        loss = (
            cost
            + shortfall * policy.shortage_usd_per_mt
            + late_tonne_days * policy.late_usd_per_mt_day
        )
    # Risk premium uses excess CVaR, so uniform shifts count once in the objective.
    components = {
        "expected_economic_cost": mean,
        "economic_tail_premium": policy.economic_tail_weight * (tail - mean),
        "expected_consequence": float((loss - cost).mean()) if loss is not None else 0.0,
        "monetized_tail_premium": policy.monetized_tail_weight * (cvar95(loss) - float(loss.mean()))
        if loss is not None
        else 0.0,
        "unresolved_research_penalty": unresolved_count * (policy.unresolved_penalty_usd or 0.0),
    }
    return RiskMetrics(
        expected_economic_cost_usd=mean,
        expected_cost_per_delivered_tonne=mean / float(delivered.mean())
        if delivered.mean() > 0
        else None,
        economic_cost_cvar95_usd=tail,
        expected_monetized_loss_usd=float(loss.mean()) if loss is not None else None,
        monetized_loss_cvar95_usd=cvar95(loss) if loss is not None else None,
        expected_shortfall_mt=float(shortfall.mean()),
        shortfall_probability=float(np.mean(shortfall > 1e-8)),
        late_delivery_probability=float(np.mean(late_tonne_days > 1e-8)),
        expected_waiting_days=float(waiting.mean()),
        expected_idle_days=float(idle.mean()),
        expected_delay_days=float(delay.mean()),
        storage_violation_probability=float(storage_violations.mean()),
        expected_delivered_mt=float(delivered.mean()),
        objective_usd=sum(components.values()),
        objective_components_usd=components,
        frequency_interpretation="CALIBRATED_SCENARIOS" if calibrated else "ASSUMPTION_OR_STRESS",
    )
