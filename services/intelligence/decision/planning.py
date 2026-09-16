"""External planning v2 orchestrator, independent of frozen v1 decision economics."""

import time

from decision.planning_explanations import break_even, explain
from decision.planning_forecasts import ForecastLookup, ForecastService, installed_forecast_service
from decision.planning_identity import planning_hash
from domain.planning_inputs import ProcurementPlanRequest
from domain.planning_results import (
    PlanAlternative,
    ProcurementPlanResult,
    RejectedAlternative,
    ScenarioSummary,
    SolverReport,
    SolverStatus,
    VesselCandidate,
    VoyagePlan,
)
from forecasting.procurement_readiness import assess_procurement_readiness
from optimization.candidate_builder import build_candidates
from optimization.contract_optimizer import contract_allocations, usable_offer
from optimization.planning_evidence import PlanningCatalog, installed_planning_catalog
from optimization.schedule_optimizer import SearchBudget, SearchLimitError, enumerate_schedules
from optimization.vessel_optimizer import evaluate_plan
from simulation.joint_scenarios import generate_joint_scenarios


def plan_procurement(
    request: ProcurementPlanRequest,
    catalog: PlanningCatalog | None = None,
    forecast_service: ForecastService | None = None,
) -> ProcurementPlanResult:
    r = request
    p = r.procurement
    blocked = []
    rejected = []
    candidates: tuple[VesselCandidate, ...] = ()
    ranked: tuple[PlanAlternative, ...] = ()
    summary = ScenarioSummary(
        status="UNAVAILABLE",
        seed=None,
        scenario_count=0,
        fingerprint=None,
        calibration_status="UNAVAILABLE",
        assumptions=(),
    )
    budget = SearchBudget(
        r.policy.maximum_states,
        r.policy.maximum_evaluations,
        time.monotonic() + r.policy.timeout_seconds,
    )
    solver_status: SolverStatus = "INPUT_REQUIRED"
    scenarios = None
    rates = None
    try:
        catalog = catalog if catalog is not None else installed_planning_catalog()
        candidates = build_candidates(r, catalog)
        rates = ForecastLookup(r, forecast_service or installed_forecast_service())
        if p.mode == "OPERATIONAL_DECISION_SUPPORT":
            validity = assess_procurement_readiness(p).operator_request_validity
            if validity.status != "READY":
                blocked.append("OPERATOR_REQUEST_EVIDENCE_REQUIRED")
        for c in candidates:
            # Readiness probe only; this does not turn an assumed parcel into a schedule.
            quantity = c.parcel.usable_capacity_mt or p.maximum_parcel_mt
            if quantity is None:
                continue
            load = min(r.loading_dates) if r.loading_dates else p.shipment_window_start
            probe = VoyagePlan(
                voyage_id="READINESS_ONLY",
                candidate_id=c.candidate_id,
                vessel_id=c.vessel_id or "INPUT_REQUIRED",
                vessel_class=c.vessel_class,
                route=c.route,
                cargo_mt=min(quantity, p.total_cargo_quantity_mt),
                loading_date=load,
                arrival_date=load,
                cycle_end=load,
                spot_review_date=p.as_of.date(),
                waiting_days=0,
                idle_days=0,
            )
            rates.rate(probe, p.as_of.date())
        if (
            p.mode == "OPERATIONAL_DECISION_SUPPORT"
            and rates.cache
            and all(rate is None for rate, _, _ in rates.cache.values())
        ):
            blocked.append("APPROVED_ROUTE_RATE_MODEL_REQUIRED")
        if not r.policy.evidence.usable(p):
            blocked.append("POLICY_EVIDENCE_REQUIRED")
        if r.cargo_schedule and not r.cargo_schedule.evidence.usable(p):
            blocked.append("SCHEDULE_EVIDENCE_REQUIRED")
        if not r.loading_dates:
            blocked.append("LOADING_DATES_REQUIRED")
        if r.reference_rates and p.mode == "OPERATIONAL_DECISION_SUPPORT":
            blocked.append("SYNTHETIC_PRODUCTION_PROHIBITED")
        for offer in r.offers:
            if not usable_offer(offer, r):
                rejected.append(
                    RejectedAlternative(
                        alternative_id=offer.offer_id,
                        reasons=("CONTRACT_TERMS_OR_RIGHTS_REQUIRED",),
                    )
                )
        scenarios = generate_joint_scenarios(r)
        if scenarios is None:
            blocked.append("SCENARIO_GENERATION_UNAVAILABLE")
        else:
            summary = scenarios.summary
        options = []
        if not blocked and scenarios:
            candidate_map = {c.candidate_id: c for c in candidates}
            for schedule in enumerate_schedules(r, candidates, budget):
                for allocation in contract_allocations(r, schedule, budget):
                    result, reasons = evaluate_plan(r, allocation, candidate_map, scenarios, rates)
                    if result:
                        options.append(result)
                    elif len(rejected) < 200:
                        rejected.append(
                            RejectedAlternative(
                                alternative_id=planning_hash(allocation)[:24], reasons=reasons
                            )
                        )
            ranked = tuple(sorted(options, key=lambda a: (a.risk.objective_usd, a.alternative_id)))
            used_offers = {
                v.contract_offer_id for a in ranked for v in a.voyages if v.contract_offer_id
            }
            rejected_ids = {x.alternative_id for x in rejected}
            for offer in r.offers:
                if offer.offer_id not in used_offers and offer.offer_id not in rejected_ids:
                    rejected.append(
                        RejectedAlternative(
                            alternative_id=offer.offer_id,
                            reasons=("CONTRACT_NOT_IN_COMPLETE_ADMISSIBLE_PLAN",),
                        )
                    )
            solver_status = "OPTIMAL_ON_DECLARED_GRID" if ranked else "INFEASIBLE"
            if not ranked:
                missing_evidence = any(
                    any(
                        reason
                        not in ("RISK_LIMIT_EXCEEDED", "CONTRACT_NOT_IN_COMPLETE_ADMISSIBLE_PLAN")
                        for reason in rejection.reasons
                    )
                    for rejection in rejected
                ) or any(
                    c.feasibility.status != "REJECTED"
                    and any(reason not in ("PARCEL_VOYAGE_LIMIT",) for reason in c.blocked_reasons)
                    for c in candidates
                )
                if missing_evidence:
                    solver_status = "INPUT_REQUIRED"
                blocked.extend(sorted({reason for x in rejected for reason in x.reasons}))
                blocked.append("NO_ADMISSIBLE_COMPLETE_SCHEDULE")
        if not ranked:
            blocked.extend(sorted({reason for c in candidates for reason in c.blocked_reasons}))
    except SearchLimitError as exc:
        solver_status = "TIMEOUT" if str(exc) == "TIMEOUT" else "LIMIT_REACHED"
        ranked = ()  # Never present an incomplete search as an optimum.
        blocked.append("OPTIMIZER_" + str(exc))
    except (ValueError, OSError, RuntimeError, ArithmeticError) as exc:
        solver_status = "FAILED"
        blocked.append("PLANNING_INPUT_OR_PROVIDER_FAILURE:" + type(exc).__name__)
        ranked = ()
    winner = ranked[0] if ranked else None
    if winner:
        blocked.extend(winner.unresolved_reasons)
        half = min(ranked, key=lambda a: (a.half_sample_objective_usd, a.alternative_id))
        summary = summary.model_copy(
            update={
                "expected_cost_relative_change": abs(
                    winner.risk.expected_economic_cost_usd - winner.half_sample_expected_cost_usd
                )
                / max(abs(winner.risk.expected_economic_cost_usd), 1),
                "cvar_relative_change": abs(
                    winner.risk.economic_cost_cvar95_usd - winner.half_sample_cvar95_usd
                )
                / max(abs(winner.risk.economic_cost_cvar95_usd), 1),
                "half_sample_winner": half.alternative_id,
                "ranking_stable": half.alternative_id == winner.alternative_id,
            }
        )
    updated = []
    for c in candidates:
        evaluated = [a for a in ranked if any(v.candidate_id == c.candidate_id for v in a.voyages)]
        forecasts = (
            tuple(
                {
                    f.forecast_id: f
                    for _, f, _ in rates.cache.values()
                    if f
                    and f.request.vessel_class == c.vessel_class
                    and f.request.origin_location_id == c.route.origin_location_id
                    and f.request.destination_location_id == c.route.destination_location_id
                }.values()
            )
            if rates
            else ()
        )
        updated.append(
            c.model_copy(
                update={
                    "forecasts": forecasts,
                    "forecast_status": forecasts[0].status
                    if forecasts
                    else "SYNTHETIC_REFERENCE"
                    if evaluated
                    else "NOT_ASSESSED",
                    "economics_status": "COMPLETE" if evaluated else "NOT_ASSESSED",
                    "risk_ready": bool(evaluated),
                }
            )
        )
    candidates = tuple(updated)
    evidence = [r.policy.evidence]
    evidence.extend(v.evidence for v in r.vessels)
    evidence.extend(x.evidence for x in r.costs)
    evidence.extend(x.evidence for x in r.offers)
    evidence.extend(x.evidence for x in r.reference_rates)
    if r.cargo_schedule:
        evidence.append(r.cargo_schedule.evidence)
    reasons = tuple(sorted(set(blocked)))
    ready = winner is not None and not reasons and p.mode == "OPERATIONAL_DECISION_SUPPORT"
    identity = planning_hash(
        [
            r,
            catalog,
            summary.fingerprint,
            sorted(f.forecast_id for _, f, _ in rates.cache.values() if f) if rates else [],
        ]
    )
    return ProcurementPlanResult(
        plan_id=identity[:24],
        request_id=p.request_id,
        as_of=p.as_of.isoformat(),
        mode=p.mode,
        status="READY_FOR_HUMAN_REVIEW" if ready else "PLANNING_ONLY" if winner else "BLOCKED",
        recommendation=winner,
        candidates=candidates,
        alternatives=ranked[:100],
        rejected_alternatives=tuple(rejected),
        scenarios=summary,
        solver=SolverReport(
            status=solver_status,
            states_visited=budget.states,
            alternatives_evaluated=budget.evaluations,
            optimality_gap=0.0 if solver_status == "OPTIMAL_ON_DECLARED_GRID" else None,
        ),
        blocked_reasons=reasons,
        assumptions=tuple(sorted({e.reference for e in evidence if e.assumption}))
        + summary.assumptions,
        explanation=explain(winner, ranked, candidates, reasons),
        break_even=break_even(winner, ranked[:20]) if winner else (),
        evidence_references=tuple(sorted({e.reference for e in evidence})),
        policy=r.policy,
        input_fingerprint=planning_hash(r),
        execution_ready=ready,
    )
