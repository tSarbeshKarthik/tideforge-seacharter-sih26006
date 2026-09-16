"""Deterministic explanations and additive-cost break-even diagnostics."""

from domain.planning_results import BreakEvenResult, PlanAlternative, VesselCandidate


def explain(
    winner: PlanAlternative | None,
    ranked: tuple[PlanAlternative, ...],
    candidates: tuple[VesselCandidate, ...],
    blocked: tuple[str, ...],
) -> tuple[str, ...]:
    if winner is None:
        return ("No complete recommendation: " + ", ".join(blocked or ("NO_ADMISSIBLE_PLAN",)),)
    ships = sorted({v.vessel_class.value + " " + v.vessel_id for v in winner.voyages})
    routes = sorted(
        {
            v.route.origin_location_id + " → " + v.route.destination_location_id
            for v in winner.voyages
        }
    )
    lines = [
        f"Selected {', '.join(ships)} across {', '.join(routes)}.",
        f"{winner.action} / {winner.contract_structure} has the lowest declared-grid "
        f"objective: ${winner.risk.objective_usd:,.2f}.",
        f"Price fixation {winner.price_fixation_fraction:.1%}; "
        f"capacity coverage {winner.capacity_coverage_fraction:.1%}; "
        f"residual spot quantity {winner.residual_spot_exposure_fraction:.1%}.",
        f"Expected economic cost ${winner.risk.expected_economic_cost_usd:,.2f}; "
        f"economic CVaR95 ${winner.risk.economic_cost_cvar95_usd:,.2f}.",
        "Objective components: "
        + ", ".join(f"{k}=${v:,.2f}" for k, v in winner.risk.objective_components_usd.items()),
        "Cost components: "
        + ", ".join(sorted({k for e in winner.economics for k in e.component_costs_usd})),
        "Tail risk is measured on the shared configured futures; "
        "it is not verified realized savings.",
    ]
    if len(ranked) > 1:
        lines.append(
            "Next alternative objective gap: "
            f"${ranked[1].risk.objective_usd - winner.risk.objective_usd:,.2f}."
        )
    lines.extend(
        f"Candidate {c.candidate_id}: {', '.join(c.blocked_reasons)}."
        for c in candidates
        if c.blocked_reasons
    )
    lines.append(
        "Execution evidence blockers: " + ", ".join(blocked)
        if blocked
        else "Analytical human-review readiness does not establish booking or terminal clearance."
    )
    return tuple(lines)


def break_even(
    winner: PlanAlternative, alternatives: tuple[PlanAlternative, ...]
) -> tuple[BreakEvenResult, ...]:
    # Objective translation equivariance: E[c+a] and CVaR(c+a) shift by a;
    # the two excess-tail premiums and all consequences remain unchanged.
    coa_fixed_mt = sum(v.contract_quantity_mt * v.price_fixed_fraction for v in winner.voyages)
    return tuple(
        BreakEvenResult(
            alternative_id=a.alternative_id,
            objective_gap_usd=a.risk.objective_usd - winner.risk.objective_usd,
            uniform_economic_cost_reduction_usd=a.risk.objective_usd - winner.risk.objective_usd,
            winner_fixed_coa_premium_to_tie_usd_per_mt=(
                (a.risk.objective_usd - winner.risk.objective_usd) / coa_fixed_mt
                if coa_fixed_mt > 0 and a.contract_structure == "REPEATED_SPOT"
                else None
            ),
            reduction_per_tonne_usd=(a.risk.objective_usd - winner.risk.objective_usd)
            / sum(v.cargo_mt for v in a.voyages),
        )
        for a in alternatives
        if a.alternative_id != winner.alternative_id
    )
