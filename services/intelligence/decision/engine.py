"""Vectorized common-random-number charter strategy enumeration."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

import numpy as np
from numpy.typing import NDArray

from domain.decision_intelligence import (
    CharterDecisionRequest,
    CharterDecisionResult,
    CharterShockRequest,
    CharterShockResult,
    CostOfWaiting,
    DecisionCandidate,
    DecisionEngineStatus,
    ExplanationFactor,
    ScenarioDefinition,
    ScenarioEstimatedImpact,
    ScenarioSetMetadata,
    ScoreDecomposition,
    ShockOverlay,
    StrategyEvaluation,
    TriangularAssumption,
)
from domain.enums import (
    ContractStructure,
    DecisionRecommendation,
    FeasibilityStatus,
    RiskProfile,
)
from domain.internal_ml import InternalMarketRegimeSignal
from domain.market import CharterDecision, CharterStrategy, DecisionLedgerEntry
from domain.provenance import SYNTHETIC_PROVENANCE


@dataclass(frozen=True)
class _ScenarioArrays:
    freight_change: NDArray[np.float64]
    bunker_change: NDArray[np.float64]
    origin_wait_days: NDArray[np.float64]
    destination_wait_days: NDArray[np.float64]
    loading_multiplier: NDArray[np.float64]
    discharge_multiplier: NDArray[np.float64]
    schedule_delay_days: NDArray[np.float64]
    open_availability_uniform: NDArray[np.float64]
    fixed_reliability_uniform: NDArray[np.float64]
    fingerprint: str


@dataclass(frozen=True)
class _Evaluated:
    result: StrategyEvaluation
    costs: NDArray[np.float64]
    policy_penalties: NDArray[np.float64]


def _regime_adjustment(request: CharterDecisionRequest) -> float:
    signal = request.market_regime_signal
    if signal is None:
        return 0.0
    mapping = request.market_regime_mapping
    raw_change = (
        signal.bounded_index_change_fraction
        if isinstance(signal, InternalMarketRegimeSignal)
        else signal.p50_index_points / signal.current_index_points - 1.0
    )
    mapped = raw_change * mapping.sensitivity
    cap = mapping.maximum_absolute_adjustment_fraction
    if isinstance(signal, InternalMarketRegimeSignal) and (mapped == 0 or cap == 0):
        return 0.0  # Canonical zero preserves the no-override scenario fingerprint.
    return max(-cap, min(cap, mapped))


def _scenario_arrays(definition: ScenarioDefinition, regime_adjustment: float) -> _ScenarioArrays:
    rng = np.random.default_rng(definition.random_seed)
    count = definition.scenario_count

    def triangular(item: TriangularAssumption) -> NDArray[np.float64]:
        if item.low == item.high:
            return np.full(count, item.low, dtype=np.float64)
        return np.asarray(rng.triangular(item.low, item.mode, item.high, count), dtype=np.float64)

    arrays = (
        triangular(definition.freight_rate_change_fraction) + regime_adjustment,
        triangular(definition.bunker_price_change_fraction),
        triangular(definition.origin_wait_days),
        triangular(definition.destination_wait_days),
        triangular(definition.loading_productivity_multiplier),
        triangular(definition.discharge_productivity_multiplier),
        triangular(definition.schedule_delay_days),
        np.asarray(rng.random(count), dtype=np.float64),
        np.asarray(rng.random(count), dtype=np.float64),
    )
    if np.any(arrays[0] <= -1) or np.any(arrays[1] <= -1):
        raise ValueError("Scenario and market-regime mapping produced a non-positive cost basis.")
    digest = hashlib.sha256()
    digest.update(
        json.dumps(
            {
                "definition": definition.model_dump(mode="json"),
                "market_regime_adjustment_fraction": regime_adjustment,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    )
    for values in arrays:
        digest.update(values.astype("<f8", copy=False).tobytes())
    return _ScenarioArrays(*arrays, fingerprint=digest.hexdigest())


def cvar95(values: NDArray[np.float64]) -> float:
    """Arithmetic mean of the worst ceil(5%) observed scenario costs."""
    if values.ndim != 1 or values.size == 0 or not np.isfinite(values).all():
        raise ValueError("CVaR requires a non-empty finite one-dimensional sample.")
    tail_count = max(1, math.ceil(values.size * 0.05))
    return float(np.partition(values, values.size - tail_count)[-tail_count:].mean())


def _portfolio(
    candidate: DecisionCandidate,
    strategy_id: str,
    risk_profile: RiskProfile,
) -> CharterStrategy:
    shares = {
        "spot_fraction": 0.0,
        "coa_fraction": 0.0,
        "time_charter_fraction": 0.0,
    }
    if candidate.contract_structure == ContractStructure.SPOT:
        shares["spot_fraction"] = 1.0
    elif candidate.contract_structure == ContractStructure.COA:
        shares["coa_fraction"] = 1.0
    elif candidate.contract_structure == ContractStructure.TIME_CHARTER:
        shares["time_charter_fraction"] = 1.0
    else:
        raise ValueError("BAREBOAT is outside the decision prototype contract scope.")
    return CharterStrategy(
        id=uuid5(NAMESPACE_URL, f"tideforge:{strategy_id}:portfolio"),
        name=f"{candidate.name} contract portfolio",
        description="Explicit candidate contract structure; no discount is inferred.",
        risk_profile=risk_profile,
        spot_fraction=shares["spot_fraction"],
        coa_fraction=shares["coa_fraction"],
        time_charter_fraction=shares["time_charter_fraction"],
    )


def _evaluate_one(
    request: CharterDecisionRequest,
    candidate: DecisionCandidate,
    fraction: float,
    scenarios: _ScenarioArrays,
) -> _Evaluated:
    cargo = request.required_cargo_mt
    open_fraction = 1.0 - fraction
    fixed_volume = cargo * fraction
    open_volume = cargo * open_fraction
    future_rate = candidate.open_market_rate_usd_per_mt * (1 + scenarios.freight_change)
    freight_cost = fixed_volume * candidate.committed_rate_usd_per_mt + open_volume * future_rate
    bunker_cost = candidate.base_bunker_cost_usd * (1 + scenarios.bunker_change)
    loading_days = candidate.base_loading_days / scenarios.loading_multiplier
    discharge_days = candidate.base_discharge_days / scenarios.discharge_multiplier
    waiting_days = scenarios.origin_wait_days + scenarios.destination_wait_days
    elapsed_common = (
        candidate.base_sailing_days
        + loading_days
        + discharge_days
        + waiting_days
        + scenarios.schedule_delay_days
    )
    review_days = (request.review_at - request.as_of).total_seconds() / 86400
    deadline_days = (request.delivery_deadline - request.as_of).total_seconds() / 86400
    fixed_late_days = np.maximum(0.0, elapsed_common - deadline_days)
    open_late_days = np.maximum(0.0, elapsed_common + review_days - deadline_days)
    weighted_late_days = fraction * fixed_late_days + open_fraction * open_late_days
    time_cost = candidate.time_cost_usd_per_day * (elapsed_common + open_fraction * review_days)
    costs = freight_cost + bunker_cost + candidate.base_non_freight_cost_usd + time_cost
    fixed_shortfall = fixed_volume * (
        scenarios.fixed_reliability_uniform > request.scenario.fixed_capacity_reliability
    )
    open_shortfall = open_volume * (
        scenarios.open_availability_uniform > request.scenario.vessel_availability_probability
    )
    shortfall = fixed_shortfall + open_shortfall
    expected_late = float(weighted_late_days.mean())
    expected_shortfall = float(shortfall.mean())
    policy = request.objective_policy
    per_scenario_policy = (
        policy.delay_penalty_usd_per_day * weighted_late_days
        + policy.shortfall_penalty_usd_per_mt * shortfall
    )
    risk_exposure = costs + per_scenario_policy
    expected = float(costs.mean())
    cvar = cvar95(risk_exposure)
    expected_risk_exposure = float(risk_exposure.mean())
    cvar_penalty = policy.cvar95_excess_weight * max(0.0, cvar - expected_risk_exposure)
    delay_penalty = policy.delay_penalty_usd_per_day * expected_late
    shortfall_penalty = policy.shortfall_penalty_usd_per_mt * expected_shortfall
    feasibility_penalty = {
        FeasibilityStatus.FEASIBLE: 0.0,
        FeasibilityStatus.CONDITIONAL: policy.conditional_feasibility_penalty_usd,
        FeasibilityStatus.UNKNOWN: policy.unknown_feasibility_penalty_usd,
        FeasibilityStatus.REJECTED: 0.0,
    }[candidate.feasibility_status]
    objective = expected + cvar_penalty + delay_penalty + shortfall_penalty + feasibility_penalty
    strategy_id = f"{candidate.candidate_id}-FIX-{round(fraction * 100):03d}"
    evaluation = StrategyEvaluation(
        strategy_id=strategy_id,
        candidate_id=candidate.candidate_id,
        candidate_name=candidate.name,
        origin_location_id=candidate.origin_location_id,
        destination_location_id=candidate.destination_location_id,
        origin_berth_id=candidate.origin_berth_id,
        destination_berth_id=candidate.destination_berth_id,
        route_id=candidate.route_id,
        route_evidence_status=candidate.route_evidence_status,
        fixation_fraction=fraction,
        open_fraction=open_fraction,
        fixed_capacity_mt=fixed_volume,
        open_capacity_mt=open_volume,
        contract_structure=candidate.contract_structure,
        feasibility_status=candidate.feasibility_status,
        feasibility_warnings=candidate.feasibility_warnings,
        expected_total_cost_usd=expected,
        median_total_cost_usd=float(np.median(costs)),
        p90_total_cost_usd=float(np.quantile(costs, 0.90)),
        p95_total_cost_usd=float(np.quantile(costs, 0.95)),
        cvar95_total_cost_usd=cvar,
        probability_cost_threshold_exceeded=(
            float(np.mean(costs > request.cost_threshold_usd))
            if request.cost_threshold_usd is not None
            else None
        ),
        late_delivery_probability=float(np.mean(weighted_late_days > 0)),
        supply_shortfall_probability=float(np.mean(shortfall > 0)),
        expected_shortfall_mt=expected_shortfall,
        expected_waiting_days=float(waiting_days.mean() + open_fraction * review_days),
        expected_waiting_cost_usd=float(
            (waiting_days.mean() + open_fraction * review_days) * candidate.time_cost_usd_per_day
        ),
        expected_late_days=expected_late,
        score=ScoreDecomposition(
            expected_cost_usd=expected,
            cvar95_excess_penalty_usd=cvar_penalty,
            delay_penalty_usd=delay_penalty,
            supply_shortfall_penalty_usd=shortfall_penalty,
            feasibility_penalty_usd=feasibility_penalty,
            total_objective_usd=objective,
        ),
        scenario_set_fingerprint=scenarios.fingerprint,
        charter_strategy=_portfolio(candidate, strategy_id, request.risk_profile),
    )
    per_scenario_policy = (
        policy.delay_penalty_usd_per_day * weighted_late_days
        + policy.shortfall_penalty_usd_per_mt * shortfall
        + feasibility_penalty
    )
    return _Evaluated(evaluation, costs, per_scenario_policy)


def _recommendation(fraction: float) -> DecisionRecommendation:
    if fraction == 0:
        return DecisionRecommendation.WAIT
    if fraction == 1:
        return DecisionRecommendation.FIX
    return DecisionRecommendation.PARTIAL_FIX


def _cost_of_waiting(evaluated: tuple[_Evaluated, ...]) -> CostOfWaiting:
    fix = min(
        (item for item in evaluated if item.result.fixation_fraction == 1),
        key=lambda item: item.result.score.total_objective_usd,
    )
    wait = min(
        (item for item in evaluated if item.result.fixation_fraction == 0),
        key=lambda item: item.result.score.total_objective_usd,
    )
    difference = wait.costs - fix.costs
    benefit = np.maximum(-difference, 0)
    downside = np.maximum(difference, 0)
    return CostOfWaiting(
        candidate_id="PORTFOLIO-BEST-FIX-VS-WAIT",
        expected_benefit_from_waiting_usd=float(benefit.mean()),
        expected_downside_from_waiting_usd=float(downside.mean()),
        downside_tail_exposure_usd=cvar95(downside),
        capacity_schedule_penalty_difference_usd=float(
            wait.policy_penalties.mean() - fix.policy_penalties.mean()
        ),
        expected_cost_difference_usd=float(difference.mean()),
        risk_adjusted_value_of_waiting_usd=(
            fix.result.score.total_objective_usd - wait.result.score.total_objective_usd
        ),
    )


def _explanation(
    winner: StrategyEvaluation,
    alternatives: tuple[StrategyEvaluation, ...],
    best_wait: StrategyEvaluation,
    waiting: CostOfWaiting,
    rejected_count: int,
) -> tuple[ExplanationFactor, ...]:
    runner_up = alternatives[0] if alternatives else winner
    return (
        ExplanationFactor(
            factor_id="OBJECTIVE_ADVANTAGE",
            message=(
                f"Selected {winner.strategy_id}; its transparent objective is lower than "
                "the runner-up by "
                f"{runner_up.score.total_objective_usd - winner.score.total_objective_usd:.2f} "
                "USD."
            ),
            value=runner_up.score.total_objective_usd - winner.score.total_objective_usd,
            unit="USD",
        ),
        ExplanationFactor(
            factor_id="CVAR95_VS_WAIT",
            message=(
                "Best-WAIT CVaR95 minus selected-strategy CVaR95 is "
                f"{best_wait.cvar95_total_cost_usd - winner.cvar95_total_cost_usd:.2f} USD."
            ),
            value=best_wait.cvar95_total_cost_usd - winner.cvar95_total_cost_usd,
            unit="USD",
        ),
        ExplanationFactor(
            factor_id="EXPECTED_COST_VS_WAIT",
            message=(
                "Best-WAIT expected economic cost minus selected expected cost is "
                f"{best_wait.expected_total_cost_usd - winner.expected_total_cost_usd:.2f} USD."
            ),
            value=best_wait.expected_total_cost_usd - winner.expected_total_cost_usd,
            unit="USD",
        ),
        ExplanationFactor(
            factor_id="LATE_DELIVERY_RISK_VS_WAIT",
            message=(
                "Selected late-delivery probability differs from the best WAIT strategy by "
                f"{winner.late_delivery_probability - best_wait.late_delivery_probability:.6f}."
            ),
            value=winner.late_delivery_probability - best_wait.late_delivery_probability,
            unit="PROBABILITY_DIFFERENCE",
        ),
        ExplanationFactor(
            factor_id="OPEN_MARKET_EXPOSURE",
            message=f"Open capacity exposure is {winner.open_fraction * 100:.1f}%.",
            value=winner.open_fraction,
            unit="FRACTION",
        ),
        ExplanationFactor(
            factor_id="WAITING_RISK_ADJUSTED_VALUE",
            message=(
                "Positive favors WAIT and negative favors FIX; calculated value is "
                f"{waiting.risk_adjusted_value_of_waiting_usd:.2f} USD."
            ),
            value=waiting.risk_adjusted_value_of_waiting_usd,
            unit="USD",
        ),
        ExplanationFactor(
            factor_id="REJECTED_CANDIDATES",
            message=f"Feasibility excluded {rejected_count} rejected candidate(s).",
            value=float(rejected_count),
            unit="COUNT",
        ),
    )


def evaluate_charter_decision(request: CharterDecisionRequest) -> CharterDecisionResult:
    """Enumerate candidate/fixation combinations using one shared sampled future."""
    adjustment = _regime_adjustment(request)
    scenarios = _scenario_arrays(request.scenario, adjustment)
    metadata = ScenarioSetMetadata(
        scenario_count=request.scenario.scenario_count,
        random_seed=request.scenario.random_seed,
        generated_at=request.as_of,
        scenario_set_fingerprint=scenarios.fingerprint,
        distribution_assumptions=request.scenario,
    )
    rejected = tuple(
        item for item in request.candidates if item.feasibility_status == FeasibilityStatus.REJECTED
    )
    eligible = tuple(
        item for item in request.candidates if item.feasibility_status != FeasibilityStatus.REJECTED
    )
    warnings = (
        request.prototype_warning,
        "Scenario distributions and objective weights are supplied assumptions, "
        "not SAIL-calibrated truth.",
        "Panamax index points are used only as an optional regime signal; "
        "no PI-to-USD/MT conversion occurs.",
        *(
            f"{item.candidate_id}: {warning}"
            for item in eligible
            for warning in item.feasibility_warnings
        ),
    )
    if not eligible:
        return CharterDecisionResult(
            status=DecisionEngineStatus.NO_EXECUTABLE_STRATEGY,
            evaluated_strategy_count=0,
            scenario_set=metadata,
            market_regime_signal=request.market_regime_signal,
            market_regime_adjustment_fraction=adjustment,
            warnings=(*warnings, "All candidates were REJECTED by feasibility."),
        )
    evaluated = tuple(
        _evaluate_one(request, candidate, fraction, scenarios)
        for candidate in eligible
        for fraction in request.fixation_fraction_grid
        if fraction <= candidate.maximum_fixation_fraction
    )
    if not any(item.result.fixation_fraction == 0 for item in evaluated) or not any(
        item.result.fixation_fraction == 1 for item in evaluated
    ):
        raise ValueError("Executable search requires at least one full FIX and one WAIT strategy.")
    ranked = tuple(
        sorted(
            evaluated,
            key=lambda item: (
                item.result.score.total_objective_usd,
                item.result.expected_total_cost_usd,
                item.result.strategy_id,
            ),
        )
    )
    winner = ranked[0].result
    alternatives = tuple(item.result for item in ranked[1:4])
    waiting = _cost_of_waiting(evaluated)
    recommendation = _recommendation(winner.fixation_fraction)
    best_wait = min(
        (item.result for item in evaluated if item.result.fixation_fraction == 0),
        key=lambda item: item.score.total_objective_usd,
    )
    candidate = next(item for item in eligible if item.candidate_id == winner.candidate_id)
    impact = ScenarioEstimatedImpact(
        comparison_strategy_id=best_wait.strategy_id,
        expected_cost_difference_usd=(
            best_wait.expected_total_cost_usd - winner.expected_total_cost_usd
        ),
        fixed_usd_exposure_difference=(
            winner.fixed_capacity_mt * candidate.committed_rate_usd_per_mt
        ),
        expected_waiting_days_difference=(
            winner.expected_waiting_days - best_wait.expected_waiting_days
        ),
        expected_waiting_cost_difference_usd=(
            winner.expected_waiting_cost_usd - best_wait.expected_waiting_cost_usd
        ),
    )
    explanation = _explanation(winner, alternatives, best_wait, waiting, len(rejected))
    decision_id = uuid5(NAMESPACE_URL, f"tideforge:{request.request_id}:decision")
    recommended_volume = request.required_cargo_mt * winner.fixation_fraction
    charter_decision = CharterDecision(
        id=decision_id,
        created_at=request.as_of,
        procurement_requirement_id=request.procurement_requirement_id,
        recommendation=recommendation,
        recommended_volume_mt=recommended_volume if recommended_volume > 0 else None,
        recommended_vessel_id=candidate.vessel_id,
        recommended_contract_structure=candidate.contract_structure,
        expected_cost_usd_per_mt=winner.expected_total_cost_usd / request.required_cargo_mt,
        cost_at_risk_p90_usd_per_mt=winner.p90_total_cost_usd / request.required_cargo_mt,
        rationale_key_factors=[item.message for item in explanation],
        optimizer_version="charter-decision-enumeration-1.0.0",
        random_seed=request.scenario.random_seed,
        provenance=SYNTHETIC_PROVENANCE,
    )
    ledger = DecisionLedgerEntry(
        id=uuid5(NAMESPACE_URL, f"tideforge:{request.request_id}:ledger"),
        created_at=request.as_of,
        procurement_requirement_id=request.procurement_requirement_id,
        decision_id=decision_id,
        recommendation_snapshot=recommendation,
        recommended_volume_mt_snapshot=(recommended_volume if recommended_volume > 0 else None),
        expected_cost_usd_per_mt_snapshot=(
            winner.expected_total_cost_usd / request.required_cargo_mt
        ),
        notes=(
            f"Scenario fingerprint {scenarios.fingerprint}; prototype quantitative "
            "decision, not an actual charter instruction."
        ),
    )
    return CharterDecisionResult(
        status=DecisionEngineStatus.DECIDED,
        evaluated_strategy_count=len(evaluated),
        recommendation=recommendation,
        fixation_fraction=winner.fixation_fraction,
        open_fraction=winner.open_fraction,
        selected_strategy=winner,
        alternatives=alternatives,
        cost_of_waiting=waiting,
        explanation=explanation,
        impact=impact,
        scenario_set=metadata,
        market_regime_signal=request.market_regime_signal,
        market_regime_adjustment_fraction=adjustment,
        charter_decision=charter_decision,
        decision_ledger_entry=ledger,
        warnings=warnings,
    )


def _shift(item: TriangularAssumption, addition: float) -> dict[str, object]:
    return {
        **item.model_dump(),
        "low": item.low + addition,
        "mode": item.mode + addition,
        "high": item.high + addition,
    }


def _scale(item: TriangularAssumption, factor: float) -> dict[str, object]:
    return {
        **item.model_dump(),
        "low": item.low * factor,
        "mode": item.mode * factor,
        "high": item.high * factor,
    }


def apply_shock(
    request: CharterDecisionRequest, shock: ShockOverlay
) -> tuple[CharterDecisionRequest, tuple[str, ...]]:
    """Change only explicitly populated scenario variables."""
    scenario = request.scenario.model_dump()
    changes = shock.changes.model_dump(exclude_none=True)
    mapping = {
        "freight_rate_change_addition": "freight_rate_change_fraction",
        "bunker_price_change_addition": "bunker_price_change_fraction",
        "origin_wait_days_addition": "origin_wait_days",
        "destination_wait_days_addition": "destination_wait_days",
        "schedule_delay_days_addition": "schedule_delay_days",
    }
    changed: list[str] = []
    for source, target in mapping.items():
        if source in changes:
            scenario[target] = _shift(getattr(request.scenario, target), changes[source])
            changed.append(target)
    for source, target in (
        ("loading_productivity_factor", "loading_productivity_multiplier"),
        ("discharge_productivity_factor", "discharge_productivity_multiplier"),
    ):
        if source in changes:
            scenario[target] = _scale(getattr(request.scenario, target), changes[source])
            changed.append(target)
    if "vessel_availability_probability_addition" in changes:
        scenario["vessel_availability_probability"] = (
            request.scenario.vessel_availability_probability
            + changes["vessel_availability_probability_addition"]
        )
        changed.append("vessel_availability_probability")
    updated = request.model_copy(
        update={
            "scenario": ScenarioDefinition.model_validate(scenario),
            "request_id": f"{request.request_id}-{shock.shock_type.value}",
        }
    )
    return updated, tuple(changed)


def evaluate_shock(request: CharterShockRequest) -> CharterShockResult:
    base = evaluate_charter_decision(request.base_request)
    shocked_request, changed = apply_shock(request.base_request, request.shock)
    shocked = evaluate_charter_decision(shocked_request)
    return CharterShockResult(
        base_result=base,
        shocked_result=shocked,
        shock_type=request.shock.shock_type,
        changed_variables=changed,
        decision_changed=(
            base.recommendation != shocked.recommendation
            or base.fixation_fraction != shocked.fixation_fraction
            or (
                base.selected_strategy is not None
                and shocked.selected_strategy is not None
                and base.selected_strategy.candidate_id != shocked.selected_strategy.candidate_id
            )
        ),
    )
