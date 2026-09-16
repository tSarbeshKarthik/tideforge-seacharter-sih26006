"""SYNTHETIC/reference pipeline validation, never evidence of market performance."""

import itertools
import time
from copy import deepcopy
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from decision.planning import plan_procurement
from decision.planning_api import api_planning_catalog
from domain.planning_inputs import ProcurementPlanRequest, VesselInput
from main import app
from optimization.candidate_builder import build_candidates, parcel_capacity
from optimization.planning_evidence import PlanningCatalog
from optimization.schedule_optimizer import SearchBudget, enumerate_schedules, satisfies_demand
from simulation.generalized_risk import cvar95
from simulation.joint_scenarios import generate_joint_scenarios
from tests.planning_samples import (
    NOW,
    ORIGIN,
    REVIEW,
    catalog,
    evidence,
    offer,
    request,
    request_dict,
    vessel,
)


def run(data: dict[str, Any] | None = None, **kwargs: Any) -> Any:
    return plan_procurement(
        ProcurementPlanRequest.model_validate(data or request_dict()), catalog(), **kwargs
    )


def add_vessel(data: dict[str, Any], cls: str, capacity: float, rate: float) -> None:
    data["procurement"]["permitted_vessel_classes"].append(cls)
    data["vessels"].append(vessel(cls, capacity))
    data["costs"].append({**deepcopy(data["costs"][0]), "vessel_id": cls})
    for day in (NOW, REVIEW):
        data["reference_rates"].append(
            {
                **deepcopy(data["reference_rates"][0]),
                "vessel_class": cls,
                "fixing_date": day,
                "usd_per_mt": rate,
            }
        )


def variable(
    dimension: str, values: list[float], probabilities: list[float], **changes: Any
) -> dict[str, Any]:
    return {
        "variable_id": dimension,
        "dimension": dimension,
        "date_from": NOW,
        "date_to": "2026-06-30",
        "values": values,
        "probabilities": probabilities,
        "dependence_group": "TEST-SHARED",
        "calibration": "STRESS",
        "evidence": evidence(),
        **changes,
    }


def test_panamax_spot_fix_wins_and_is_not_production() -> None:
    r = run()
    assert r.status == "PLANNING_ONLY" and not r.execution_ready
    assert r.recommendation.action == "FIX_NOW"
    assert r.recommendation.contract_structure == "REPEATED_SPOT"
    assert r.recommendation.risk.expected_economic_cost_usd == 2100
    assert r.recommendation.voyages[0].vessel_class == "PANAMAX"
    assert r.solver.status == "OPTIMAL_ON_DECLARED_GRID" and r.solver.optimality_gap == 0


def test_four_classes_and_port_constraint_rejection() -> None:
    d = request_dict()
    for cls, cap, rate in [("SUPRAMAX", 60, 30), ("HANDYSIZE", 30, 30), ("CAPESIZE", 200, 1)]:
        add_vessel(d, cls, cap, rate)
    r = run(d)
    assert len({c.vessel_class for c in r.candidates}) == 4
    cape = next(c for c in r.candidates if c.vessel_class == "CAPESIZE")
    assert cape.feasibility.status == "REJECTED"
    assert all(v.vessel_class != "CAPESIZE" for v in r.recommendation.voyages)
    handy = next(c for c in r.candidates if c.vessel_class == "HANDYSIZE")
    assert handy.feasibility.status == "FEASIBLE" and handy.parcel.number_of_voyages == 4
    assert not handy.parcel.can_fulfill


def test_supramax_can_win() -> None:
    d = request_dict()
    add_vessel(d, "SUPRAMAX", 60, 10)
    r = run(d)
    assert {v.vessel_class for v in r.recommendation.voyages} == {"SUPRAMAX"}
    assert sum(v.cargo_mt for v in r.recommendation.voyages) == 100


@pytest.mark.parametrize(("rate", "expected"), [(15, "SHORT_TERM_COA"), (30, "REPEATED_SPOT")])
def test_coa_wins_only_when_economically_better(rate: float, expected: str) -> None:
    d = request_dict()
    d["offers"] = [offer(rate)]
    assert run(d).recommendation.contract_structure == expected


def test_medium_term_offer_supported() -> None:
    d = request_dict()
    o = offer()
    o["structure"] = "MEDIUM_TERM_COA"
    d["offers"] = [o]
    assert run(d).recommendation.contract_structure == "MEDIUM_TERM_COA"


def test_partial_coverage_wins_with_contract_limit() -> None:
    d = request_dict()
    o = offer(1)
    o["maximum_quantity_mt"] = 50
    o["maximum_parcel_mt"] = 50
    d["offers"] = [o]
    r = run(d)
    assert r.recommendation.contract_structure == "PARTIAL_COVERAGE"
    assert r.recommendation.capacity_coverage_fraction == 0.5
    assert r.recommendation.residual_spot_exposure_fraction == 0.5


def test_wait_wins_with_governed_future_rate() -> None:
    d = request_dict()
    d["reference_rates"][1]["usd_per_mt"] = 10
    r = run(d)
    assert r.recommendation.action == "WAIT_TO_REVIEW_DATE"
    assert r.recommendation.price_fixation_fraction == 0


def test_capacity_coverage_is_not_price_fixation() -> None:
    d = request_dict()
    o = offer()
    o.update(
        price_fixed_fraction=0,
        fixed_rate_usd_per_mt=None,
        floating_multiplier=0.5,
        floating_spread_usd_per_mt=0,
    )
    d["offers"] = [o]
    r = run(d)
    assert r.recommendation.capacity_coverage_fraction == 1
    assert r.recommendation.price_fixation_fraction == 0
    assert r.recommendation.residual_spot_exposure_fraction == 0


def test_unknown_position_blocks_without_invented_availability() -> None:
    d = request_dict()
    d["vessels"][0]["position"] = None
    r = run(d)
    assert r.recommendation is None and "POSITIONING_UNKNOWN" in r.blocked_reasons
    assert r.candidates[0].positioning.ballast_cost_usd is None


def test_ais_position_does_not_imply_commercial_availability() -> None:
    d = request_dict()
    d["vessels"][0]["position"]["commercially_available_from"] = None
    assert run(d).recommendation is None


def test_ballast_can_change_vessel_winner() -> None:
    d = request_dict()
    add_vessel(d, "SUPRAMAX", 100, 21)
    assert run(d).recommendation.voyages[0].vessel_class == "PANAMAX"
    d["vessels"][0]["position"]["location_id"] = "SYNTHETIC-REMOTE"
    cat = catalog().model_dump(mode="json")
    route = deepcopy(cat["distances"][0])
    route.update(origin="SYNTHETIC-REMOTE", destination=ORIGIN, distance_nm=720)
    cat["distances"].append(route)
    r = plan_procurement(
        ProcurementPlanRequest.model_validate(d), PlanningCatalog.model_validate(cat)
    )
    assert r.recommendation.voyages[0].vessel_class == "SUPRAMAX"
    assert (
        next(c for c in r.candidates if c.vessel_class == "PANAMAX").positioning.ballast_cost_usd
        == 300
    )


def test_inventory_constraints_force_two_deliveries() -> None:
    d = request_dict()
    d["cargo_schedule"] = {
        "periods": [
            {"due_date": "2026-06-10", "quantity_mt": 50},
            {"due_date": "2026-06-20", "quantity_mt": 50},
        ],
        "initial_inventory_mt": 0,
        "minimum_inventory_mt": 0,
        "maximum_inventory_mt": 50,
        "evidence": evidence(),
    }
    r = run(d)
    assert len(r.recommendation.voyages) == 2
    assert [v.loading_date.isoformat() for v in r.recommendation.voyages] == d["loading_dates"]
    assert [v.cargo_mt for v in r.recommendation.voyages] == [50, 50]


def test_infeasible_schedule_is_explicit() -> None:
    d = request_dict()
    d["cargo_schedule"] = {
        "periods": [{"due_date": "2026-06-06", "quantity_mt": 100}],
        "evidence": evidence(),
    }
    r = run(d)
    assert r.recommendation is None and r.solver.status == "INFEASIBLE"


def test_stress_availability_changes_spot_winner_to_coa() -> None:
    d = request_dict()
    d["offers"] = [offer(23)]
    assert run(d).recommendation.contract_structure == "REPEATED_SPOT"
    d["scenarios"]["variables"] = [variable("AVAILABILITY_FRACTION", [0, 1], [0.2, 0.8])]
    d["policy"].update(shortage_usd_per_mt=100, late_usd_per_mt_day=0, monetized_tail_weight=0.5)
    r = run(d)
    assert r.recommendation.contract_structure == "SHORT_TERM_COA"
    assert r.recommendation.risk.monetized_loss_cvar95_usd is not None
    assert r.scenarios.calibration_status == "ASSUMPTION_OR_STRESS"


def test_no_future_oracle_even_when_each_future_has_a_cheaper_action() -> None:
    d = request_dict()
    d["reference_rates"][1]["usd_per_mt"] = 20
    d["scenarios"]["variables"] = [
        variable("FREIGHT_MULTIPLIER", [0.25, 2], [0.5, 0.5], date_from=REVIEW)
    ]
    d["policy"]["economic_tail_weight"] = 0
    r = run(d)
    assert r.recommendation.action == "FIX_NOW"
    # A cheating scenario-wise min(20, future_rate) would score far below the committed policy.
    assert r.recommendation.risk.expected_economic_cost_usd == 2100
    assert all(len({v.spot_review_date for v in a.voyages}) <= 2 for a in r.alternatives)


def test_missing_future_horizon_blocks_wait_not_full_fix() -> None:
    d = request_dict()
    d["reference_rates"] = d["reference_rates"][:1]
    r = run(d)
    assert r.recommendation.action == "FIX_NOW"
    assert any("RATE_MODEL_REQUIRED" in x.reasons for x in r.rejected_alternatives)


@pytest.mark.parametrize("count", [20, 23, 100, 5000])
def test_cvar_fractional_tail(count: int) -> None:
    x = np.arange(count, dtype=float)
    tail = sorted(x, reverse=True)
    mass = count * 0.05
    whole = int(mass)
    expected = (sum(tail[:whole]) + (mass - whole) * (tail[whole] if whole < count else 0)) / mass
    assert cvar95(x) == pytest.approx(expected)


def test_scenarios_reproduce_and_common_dependence_is_explicit() -> None:
    d = request_dict()
    d["scenarios"]["variables"] = [
        variable("FREIGHT_MULTIPLIER", [1, 2], [0.5, 0.5]),
        variable("BUNKER_MULTIPLIER", [1, 2], [0.5, 0.5]),
    ]
    a = generate_joint_scenarios(ProcurementPlanRequest.model_validate(d))
    b = generate_joint_scenarios(ProcurementPlanRequest.model_validate(d))
    assert a and b and a.summary == b.summary
    assert np.array_equal(a.draws["FREIGHT_MULTIPLIER"], a.draws["BUNKER_MULTIPLIER"])
    assert np.array_equal(a.draws["FREIGHT_MULTIPLIER"], b.draws["FREIGHT_MULTIPLIER"])


@pytest.mark.parametrize(
    "dimension",
    [
        "FREIGHT_MULTIPLIER",
        "BUNKER_MULTIPLIER",
        "WAITING_DAYS",
        "PRODUCTIVITY_MULTIPLIER",
        "AVAILABILITY_FRACTION",
        "DELAY_DAYS",
        "DEMAND_MULTIPLIER",
        "DISRUPTION_DAYS",
    ],
)
def test_all_joint_dimensions_configurable(dimension: str) -> None:
    d = request_dict()
    d["scenarios"]["variables"] = [variable(dimension, [1], [1])]
    assert generate_joint_scenarios(ProcurementPlanRequest.model_validate(d)) is not None


def test_double_counting_is_blocked() -> None:
    d = request_dict()
    d["costs"].append({**deepcopy(d["costs"][0]), "component": "BUNKER"})
    r = run(d)
    assert r.recommendation is None and "DOUBLE_COUNT_BUNKER" in r.blocked_reasons


def test_missing_material_cost_is_not_zero() -> None:
    d = request_dict()
    d["costs"] = []
    r = run(d)
    assert r.recommendation is None and "COST_INPUT_REQUIRED_PORT" in r.blocked_reasons
    assert r.solver.status == "INPUT_REQUIRED"


def test_dwt_never_becomes_cargo_capacity() -> None:
    d = vessel()
    d["usable_capacity_mt"] = None
    assert parcel_capacity(VesselInput.model_validate(d)) is None


def test_cubic_and_draft_parcel_caps() -> None:
    d = vessel()
    d.update(cubic_capacity_m3=80, stowage_factor_m3_per_mt=2, draft_limited_cargo_mt=30)
    assert parcel_capacity(VesselInput.model_validate(d)) == 30


def test_cubic_capacity_without_density_is_unknown() -> None:
    d = vessel()
    d.update(cubic_capacity_m3=80)
    assert parcel_capacity(VesselInput.model_validate(d)) is None


def test_excess_cargo_and_missing_dwt_allowance_rejected() -> None:
    for change in ({"usable_capacity_mt": 200}, {"noncargo_dwt_mt": None}):
        with pytest.raises(ValidationError):
            VesselInput.model_validate({**vessel(), **change})


def test_duplicate_vessel_identity_rejected() -> None:
    d = request_dict()
    d["vessels"].append(deepcopy(d["vessels"][0]))
    with pytest.raises(ValidationError):
        ProcurementPlanRequest.model_validate(d)


def test_missing_vessel_produces_unknown_candidates() -> None:
    r = request(vessels=())
    c = build_candidates(r, catalog())[0]
    assert c.profile_kind == "INPUT_REQUIRED" and c.feasibility.status == "UNKNOWN"
    assert c.parcel.usable_capacity_mt is None


def test_unknown_port_can_only_rank_in_explicit_research_policy() -> None:
    d = request_dict()
    d["alternative_routes"][0]["destination_berth_id"] = "UNKNOWN"
    assert run(d).recommendation is None
    d["policy"].update(allow_unresolved_research=True, unresolved_penalty_usd=500)
    r = run(d)
    assert r.recommendation and not r.execution_ready
    assert "FEASIBILITY_UNKNOWN" in r.blocked_reasons
    assert r.recommendation.risk.objective_components_usd["unresolved_research_penalty"] == 500


def test_normal_operational_missing_model_blocks() -> None:
    d = request_dict()
    d["procurement"]["mode"] = "OPERATIONAL_DECISION_SUPPORT"
    d["reference_rates"] = []
    r = run(d)
    assert r.recommendation is None and not r.execution_ready
    assert "APPROVED_ROUTE_RATE_MODEL_REQUIRED" in r.blocked_reasons
    assert r.candidates[0].forecasts[0].point_estimate_usd_per_mt is None


def test_synthetic_rates_cannot_enter_operational_mode() -> None:
    d = request_dict()
    d["procurement"]["mode"] = "OPERATIONAL_DECISION_SUPPORT"
    r = run(d)
    assert r.recommendation is None and "SYNTHETIC_PRODUCTION_PROHIBITED" in r.blocked_reasons


@pytest.mark.parametrize("target", ["vessel", "cost", "policy", "scenario", "rate"])
def test_expired_evidence_fails_closed(target: str) -> None:
    d = request_dict()
    ev = {
        "vessel": d["vessels"][0]["evidence"],
        "cost": d["costs"][0]["evidence"],
        "policy": d["policy"]["evidence"],
        "scenario": d["scenarios"]["deterministic_assumption"],
        "rate": d["reference_rates"][0]["evidence"],
    }[target]
    ev["valid_until"] = "2026-05-15T00:00:00Z"
    assert run(d).recommendation is None


def test_missing_coa_terms_excluded_without_forcing_coa() -> None:
    d = request_dict()
    o = offer(1)
    o["nomination_rule"] = None
    d["offers"] = [o]
    r = run(d)
    assert r.recommendation.contract_structure == "REPEATED_SPOT"
    assert any(x.alternative_id == "TEST-COA" for x in r.rejected_alternatives)


def test_missing_scenarios_returns_null() -> None:
    d = request_dict()
    d["scenarios"] = None
    r = run(d)
    assert r.recommendation is None and r.scenarios.status == "UNAVAILABLE"


@pytest.mark.parametrize("bound", ["maximum_states", "maximum_evaluations"])
def test_bounded_search_never_presents_partial_search_as_optimum(bound: str) -> None:
    d = request_dict()
    d["policy"][bound] = 1
    r = run(d)
    assert r.solver.status == "LIMIT_REACHED" and r.recommendation is None
    assert r.solver.optimality_gap is None


def test_timeout_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    ticks = iter([0, 1000])
    monkeypatch.setattr("decision.planning.time.monotonic", lambda: next(ticks))
    r = run()
    assert r.solver.status == "TIMEOUT" and r.recommendation is None


def test_provider_failure_is_explicit() -> None:
    def broken(_: Any) -> Any:
        raise RuntimeError("test failure")

    d = request_dict()
    d["reference_rates"] = []
    r = run(d, forecast_service=broken)
    assert r.solver.status == "FAILED" and r.recommendation is None


def test_inventory_and_schedule_demand_conservation() -> None:
    r = request()
    schedules = list(
        enumerate_schedules(
            r, build_candidates(r, catalog()), SearchBudget(1000, 1000, time.monotonic() + 30)
        )
    )
    assert schedules
    for s in schedules:
        assert sum(v.cargo_mt for v in s) == 100 and satisfies_demand(r, s)
        for a, b in itertools.combinations(s, 2):
            if a.vessel_id == b.vessel_id:
                assert a.cycle_end <= b.loading_date


def test_small_enumeration_matches_independent_oracle() -> None:
    r = run()
    # One 100 tonne voyage costs 2100; two 50 tonne voyages cost 2200.
    oracle = min(q * 20 + 100 * voyages for q, voyages in [(100, 1), (100, 2)])
    assert r.recommendation.risk.objective_usd == oracle
    assert len(r.alternatives) == 15


def test_nonzero_research_penalty_required() -> None:
    d = request_dict()
    d["policy"]["allow_unresolved_research"] = True
    with pytest.raises(ValidationError):
        ProcurementPlanRequest.model_validate(d)


def test_additive_break_even_matches_objective_gap() -> None:
    r = run()
    assert r.break_even
    for b in r.break_even:
        alt = next(a for a in r.alternatives if a.alternative_id == b.alternative_id)
        assert b.uniform_economic_cost_reduction_usd == pytest.approx(
            alt.risk.objective_usd - r.recommendation.risk.objective_usd
        )


def test_request_repeat_is_deterministic_including_generated_vessel_id() -> None:
    d = request_dict()
    del d["vessels"][0]["particulars"]["id"]
    assert run(d).model_dump() == run(d).model_dump()


def test_current_commitment_prevents_duplicate_capacity() -> None:
    d = request_dict()
    d["vessels"][0]["commitments"] = [
        {
            "start": "2026-06-01",
            "end": "2026-06-30",
            "location_after": ORIGIN,
            "evidence": evidence(),
        }
    ]
    assert run(d).recommendation is None


@pytest.mark.parametrize(
    "endpoint",
    ["procurement-plan", "vessel-candidates", "contract-comparison", "scenario-analysis"],
)
def test_typed_api_end_to_end(endpoint: str) -> None:
    app.dependency_overrides[api_planning_catalog] = catalog
    try:
        response = TestClient(app).post("/v1/planning/" + endpoint, json=request_dict())
        assert response.status_code == 200, response.text
        body = response.json()
        if endpoint == "contract-comparison":
            body = body["plan"]
        if endpoint != "vessel-candidates":
            assert body["status"] == "PLANNING_ONLY" and not body["execution_ready"]
    finally:
        app.dependency_overrides.pop(api_planning_catalog)


def test_api_rejects_preranked_candidate_and_extra_fields() -> None:
    d = request_dict()
    d["winner"] = "PANAMAX"
    assert TestClient(app).post("/v1/planning/procurement-plan", json=d).status_code == 422


def test_forecast_lookup_does_not_convert_index_or_reference_voyage_cost() -> None:
    d = request_dict()
    d["reference_rates"] = []
    r = run(d)
    assert r.recommendation is None
    assert "RATE_MODEL_REQUIRED" in r.blocked_reasons


def test_generated_typescript_contracts_match_python_wire_schema() -> None:
    from scripts.generate_planning_types import DESTINATION, render

    assert DESTINATION.read_text() == render()


def test_return_ballast_cost_cannot_be_implicitly_zero() -> None:
    d = request_dict()
    d["vessels"][0]["return_ballast_cost_usd"] = None
    d["procurement"]["maximum_parcel_mt"] = 50.0
    r = run(d)
    assert r.recommendation is None and "BALLAST_COST_REQUIRED" in r.blocked_reasons


def test_convergence_reports_full_objective_including_consequences() -> None:
    d = request_dict()
    d["scenarios"]["variables"] = [variable("AVAILABILITY_FRACTION", [0, 1], [0.1, 0.9])]
    d["policy"].update(shortage_usd_per_mt=100, late_usd_per_mt_day=1, monetized_tail_weight=0.5)
    r = run(d)
    assert r.scenarios.ranking_stable is not None
    assert r.scenarios.expected_cost_relative_change is not None
    assert r.scenarios.cvar_relative_change is not None
    assert (
        r.recommendation.risk.monetized_loss_cvar95_usd
        > r.recommendation.risk.economic_cost_cvar95_usd
    )


def test_fixed_coa_premium_break_even() -> None:
    d = request_dict()
    d["offers"] = [offer(15)]
    r = run(d)
    b = next(x for x in r.break_even if x.winner_fixed_coa_premium_to_tie_usd_per_mt is not None)
    assert b.winner_fixed_coa_premium_to_tie_usd_per_mt >= 5


def test_scenario_delay_propagates_to_reused_vessel() -> None:
    d = request_dict()
    d["procurement"]["maximum_parcel_mt"] = 50.0
    d["scenarios"]["variables"] = [variable("DELAY_DAYS", [10], [1], date_to="2026-06-05")]
    r = run(d)
    assert len(r.recommendation.voyages) == 2
    # First voyage delayed ten days; next loading waits at least seven days for its cycle.
    assert r.recommendation.risk.expected_delay_days == 17
    assert r.recommendation.risk.expected_idle_days >= 0


def test_known_alternative_position_does_not_fabricate_employment() -> None:
    d = request_dict()
    d["vessels"][0]["alternative_positions"] = [deepcopy(d["vessels"][0]["position"])]
    d["vessels"][0]["position"] = None
    r = run(d)
    assert r.recommendation is not None
    assert all(c.positioning.alternative_employment == "INPUT_REQUIRED" for c in r.candidates)


def test_repeated_position_options_cannot_duplicate_one_vessel() -> None:
    d = request_dict()
    d["vessels"][0]["alternative_positions"] = [deepcopy(d["vessels"][0]["position"])]
    d["loading_dates"] = ["2026-06-05"]
    d["procurement"]["maximum_parcel_mt"] = 50.0
    assert run(d).recommendation is None


def test_multiport_candidate_comparison() -> None:
    d = request_dict()
    dest2 = "SYNTHETIC-DESTINATION-2"
    route = deepcopy(d["alternative_routes"][0])
    route["destination_location_id"] = dest2
    d["alternative_routes"].append(route)
    d["costs"].append({**deepcopy(d["costs"][0]), "destination_location_id": dest2})
    for rate in list(d["reference_rates"]):
        d["reference_rates"].append(
            {**deepcopy(rate), "destination_location_id": dest2, "usd_per_mt": 10}
        )
    cat = catalog().model_dump(mode="json")
    cat["ports"].append({**deepcopy(cat["ports"][1]), "location_id": dest2})
    cat["distances"].append({**deepcopy(cat["distances"][0]), "destination": dest2})
    r = plan_procurement(
        ProcurementPlanRequest.model_validate(d), PlanningCatalog.model_validate(cat)
    )
    assert r.recommendation.voyages[0].route.destination_location_id == dest2


def test_all_required_geography_names_represented_without_fake_limits() -> None:
    from forecasting.location_scope import load_location_scope

    names = {x.name for x in load_location_scope().locations}
    assert {
        "Australia",
        "United States",
        "Mozambique",
        "Russia",
        "Indonesia",
        "Paradip",
        "Visakhapatnam / Vizag",
        "Gangavaram",
        "Gopalpur",
        "Dhamra",
        "Sagar",
        "Sandheads",
        "Haldia",
    } <= names
    for location in load_location_scope().locations:
        if location.evidence_status == "EVIDENCE_REQUIRED":
            assert location.readiness_status == "UNKNOWN" and not location.reference_paths


@pytest.mark.parametrize(
    "location",
    [
        "PORT-GANGAVARAM",
        "PORT-GOPALPUR",
        "PORT-DHAMRA",
        "AREA-SAGAR",
        "AREA-SANDHEADS",
        "PORT-HALDIA",
    ],
)
def test_uninstalled_port_remains_unknown(location: str) -> None:
    d = request_dict()
    d["procurement"]["destination_location_id"] = location
    d["alternative_routes"] = []
    r = plan_procurement(ProcurementPlanRequest.model_validate(d), PlanningCatalog())
    assert r.recommendation is None
    assert all(c.feasibility.status == "UNKNOWN" for c in r.candidates)
    assert all(c.route_distance_nm is None for c in r.candidates)


def test_future_port_evidence_not_used() -> None:
    cat = catalog().model_dump(mode="json")
    cat["ports"][0]["evidence"]["available_at"] = "2026-06-10T00:00:00Z"
    r = plan_procurement(request(), PlanningCatalog.model_validate(cat))
    assert r.recommendation is None and r.candidates[0].feasibility.status == "UNKNOWN"


def test_dbct_existing_unknown_not_replaced_by_synthetic_catalog() -> None:
    from optimization.planning_evidence import port_feasibility

    d = request_dict()
    p = d["procurement"]
    p.update(
        as_of="2026-09-16T00:00:00Z",
        contract_horizon_start="2026-09-16",
        shipment_window_start="2026-10-01",
        shipment_window_end="2026-10-20",
        contract_horizon_end="2026-11-01",
    )
    d["loading_dates"] = ["2026-10-01"]
    d["review_dates"] = ["2026-09-20"]
    r = ProcurementPlanRequest.model_validate(d)
    result = port_feasibility(
        "TERMINAL-DBCT", "DBCT-BERTH-1", r.vessels[0], r.procurement, catalog()
    )
    assert result.status == "UNKNOWN"


def test_missing_route_endpoints_remain_null() -> None:
    cat = catalog().model_copy(update={"distances": ()})
    r = plan_procurement(request(), cat)
    assert r.recommendation is None and r.candidates[0].route_distance_nm is None


def test_condition_retained_and_not_cleared() -> None:
    cat = catalog().model_dump(mode="json")
    cat["ports"][0]["conditions"] = ["TEST terminal confirmation required"]
    r = plan_procurement(request(), PlanningCatalog.model_validate(cat))
    assert r.recommendation is None
    assert r.candidates[0].feasibility.status == "CONDITIONAL"
    assert r.candidates[0].feasibility.conditions == ("TEST terminal confirmation required",)


def test_ambiguous_scenario_overlap_rejected() -> None:
    d = request_dict()
    v = variable("DELAY_DAYS", [1], [1])
    d["scenarios"]["variables"] = [v, {**v, "variable_id": "OTHER"}]
    with pytest.raises(ValidationError):
        ProcurementPlanRequest.model_validate(d)


def test_request_budget_has_horizon_bound() -> None:
    d = request_dict()
    d["procurement"]["contract_horizon_end"] = "2030-01-01"
    with pytest.raises(ValidationError):
        ProcurementPlanRequest.model_validate(d)


def test_invalid_installed_planning_catalog_returns_503(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{} broken")
    monkeypatch.setenv("TIDEFORGE_PLANNING_EVIDENCE", str(path))
    result = TestClient(app).post("/v1/planning/procurement-plan", json=request_dict())
    assert result.status_code == 503


def test_partial_fix_benchmark_always_included() -> None:
    r = run()
    assert any(a.action == "PARTIAL_FIX" for a in r.alternatives)
    assert any(a.action == "WAIT_TO_REVIEW_DATE" for a in r.alternatives)
    assert any(a.action == "FIX_NOW" for a in r.alternatives)


def test_owner_cost_scope_does_not_add_embedded_freight() -> None:
    d = request_dict()
    b = d["procurement"]["commercial_basis"]
    b["cost_scope"]["perspective"] = "OWNER_OPERATOR"
    for line in b["cost_scope"]["allocations"]:
        line["treatment"] = (
            "SEPARATE" if line["component"] in ("PORT", "BUNKER", "BALLAST") else "EXCLUDED"
        )
    for rate in d["reference_rates"]:
        rate["commercial_basis"] = deepcopy(b)
    d["costs"].append({**deepcopy(d["costs"][0]), "component": "BUNKER", "amount_usd": 300})
    r = run(d)
    assert r.recommendation.risk.expected_economic_cost_usd == 400
    assert "QUOTED_FREIGHT" not in r.recommendation.economics[0].component_costs_usd


def test_joint_plan_can_require_two_different_vessels() -> None:
    d = request_dict()
    d["vessels"] = [vessel("PANAMAX", 50)]
    d["procurement"]["maximum_parcel_mt"] = 50.0
    d["loading_dates"] = ["2026-06-05"]
    add_vessel(d, "SUPRAMAX", 50, 21)
    r = run(d)
    assert r.recommendation is not None
    assert {v.vessel_id for v in r.recommendation.voyages} == {"PANAMAX", "SUPRAMAX"}
    assert sum(v.cargo_mt for v in r.recommendation.voyages) == 100


def test_earlier_delay_reduces_idle_gap_without_delaying_next_loading() -> None:
    d = request_dict()
    d["procurement"]["maximum_parcel_mt"] = 50.0
    baseline = run(d)
    d["scenarios"]["variables"] = [variable("DELAY_DAYS", [1], [1], date_to="2026-06-05")]
    changed = run(d)
    assert (
        changed.recommendation.risk.expected_idle_days
        == baseline.recommendation.risk.expected_idle_days - 1
    )
    assert changed.recommendation.risk.expected_delay_days == 1


def test_scenario_economic_component_totals_reconcile() -> None:
    d = request_dict()
    b = d["procurement"]["commercial_basis"]
    for allocation in b["cost_scope"]["allocations"]:
        if allocation["component"] == "BUNKER":
            allocation["treatment"] = "SEPARATE"
    for rate in d["reference_rates"]:
        rate["commercial_basis"] = deepcopy(b)
    d["costs"].append({**deepcopy(d["costs"][0]), "component": "BUNKER", "amount_usd": 100})
    d["scenarios"]["variables"] = [variable("BUNKER_MULTIPLIER", [2, 3], [0.5, 0.5])]
    r = run(d)
    assert sum(e.total_usd for e in r.recommendation.economics) == pytest.approx(
        r.recommendation.risk.expected_economic_cost_usd
    )
    for e in r.recommendation.economics:
        assert sum(e.component_costs_usd.values()) == pytest.approx(e.total_usd)


def operational_boundary_test() -> tuple[ProcurementPlanRequest, PlanningCatalog]:
    """SYNTHETIC assertions of trusted-source metadata to test production gates, never installed."""
    d = request_dict()
    d["reference_rates"] = []
    d["procurement"]["mode"] = "OPERATIONAL_DECISION_SUPPORT"
    cat = catalog().model_dump(mode="json")

    def assertions(value: Any) -> None:
        if isinstance(value, dict):
            if "operational_use" in value:
                value.update(quality="AUTHORITATIVE", operational_use=True)
            for v in value.values():
                assertions(v)
        elif isinstance(value, list):
            for v in value:
                assertions(v)

    assertions(d)
    assertions(cat)
    for port in cat["ports"]:
        port["evidence"]["assumption"] = False
    d["vessels"][0]["kind"] = "ACTUAL"
    d["vessels"][0]["evidence"]["assumption"] = False
    d["vessels"][0]["particulars"]["provenance"] = {
        "source_name": "SYNTHETIC TEST assertion of external provenance",
        "quality_class": "ENTERPRISE",
        "is_synthetic": False,
    }
    cat["distances"][0]["label"] = "GOVERNED_ANALYTICAL_DISTANCE"
    d["procurement"]["operator_evidence"] = [
        {
            "field_name": k,
            "source_reference": "test://synthetic-assertion-never-real-evidence",
            "available_at": "2026-05-01T00:00:00Z",
            "provenance_quality": "ENTERPRISE",
            "is_assumption": False,
        }
        for k in d["procurement"]
        if k != "operator_evidence"
    ]
    return ProcurementPlanRequest.model_validate(d), PlanningCatalog.model_validate(cat)


def test_approved_runtime_boundary_can_produce_human_review_result() -> None:
    from domain.route_rate_forecasting import RouteRateForecastResult

    r, cat = operational_boundary_test()

    def approved(req: Any) -> RouteRateForecastResult:
        return RouteRateForecastResult(
            status="FORECAST",
            forecast_id=req.fixing_horizon_start.isoformat(),
            request=req,
            point_estimate_usd_per_mt=20,
            point_estimator="MEAN",
            interval_status="POINT_ONLY",
            interval_reason="TEST boundary stub",
            model_id="TEST-ONLY-ASSERTION-OF-APPROVED-BOUNDARY",
            model_version="TEST",
            dataset_id="TEST",
            training_cutoff="2026-05-01T00:00:00Z",
            feature_set_version="TEST",
            segment_support_status="SUPPORTED",
            observation_support=100,
            ood_warnings=(),
            rights_status="CLEARED",
            blocked_reasons=(),
            evidence={
                "dataset_fingerprint": "a" * 64,
                "artifact_semantic_hash": "b" * 64,
                "evaluation_fingerprint": "c" * 64,
                "feature_fingerprint": "d" * 64,
                "history_fixture_groups": (),
                "claims_boundary": "GOVERNED_FIXTURE_EVALUATION",
            },
        )

    result = plan_procurement(r, cat, approved)
    assert result.status == "READY_FOR_HUMAN_REVIEW", result.blocked_reasons
    assert result.execution_ready and not result.booking_clearance
    assert result.recommendation.forecasts
    # The exact same governed-input assertion still cannot run against normal empty registry.
    normal = plan_procurement(r, cat)
    assert normal.recommendation is None
    assert "APPROVED_ROUTE_RATE_MODEL_REQUIRED" in normal.blocked_reasons


def test_operational_unknown_port_blocks_even_with_research_override() -> None:
    r, cat = operational_boundary_test()
    data = r.model_dump(mode="json")
    data["policy"].update(allow_unresolved_research=True, unresolved_penalty_usd=1)
    data["alternative_routes"][0]["destination_berth_id"] = "MISSING"
    result = plan_procurement(ProcurementPlanRequest.model_validate(data), cat)
    assert result.recommendation is None and not result.execution_ready
    assert "FEASIBILITY_UNKNOWN" in result.blocked_reasons


def test_port_non_authoritative_operational_limits_are_unknown() -> None:
    from optimization.planning_evidence import port_feasibility

    r, cat = operational_boundary_test()
    data = cat.model_dump(mode="json")
    data["ports"][0]["evidence"]["quality"] = "ENTERPRISE"
    f = port_feasibility(
        ORIGIN, "TEST-1", r.vessels[0], r.procurement, PlanningCatalog.model_validate(data)
    )
    assert f.status == "UNKNOWN"


def test_infinite_existing_vessel_particulars_rejected_at_new_boundary() -> None:
    d = vessel()
    d["particulars"]["speed_laden_knots"] = float("inf")
    with pytest.raises(ValidationError):
        VesselInput.model_validate(d)


def test_country_label_cannot_be_promoted_to_a_berth() -> None:
    from optimization.planning_evidence import port_feasibility

    cat = catalog().model_dump(mode="json")
    cat["ports"][0]["location_id"] = "COUNTRY-AU"
    r = request()
    result = port_feasibility(
        "COUNTRY-AU", "TEST-1", r.vessels[0], r.procurement, PlanningCatalog.model_validate(cat)
    )
    assert result.status == "UNKNOWN"
    assert result.constraints[0].reason == "RESOLVED_PORT_OR_TERMINAL_REQUIRED"


def test_server_constructs_berth_alternatives_without_operator_ranking() -> None:
    d = request_dict()
    d["alternative_routes"] = []
    result = run(d)
    assert result.recommendation is not None
    assert result.candidates[0].route.origin_berth_id == "TEST-1"
    assert result.candidates[0].route.destination_berth_id == "TEST-1"


def test_same_route_distance_evaluated_once_across_vessels(monkeypatch: pytest.MonkeyPatch) -> None:
    import optimization.candidate_builder as builder

    d = request_dict()
    add_vessel(d, "SUPRAMAX", 100, 21)
    original = builder.distance_for
    calls = []

    def count(*args: Any) -> Any:
        calls.append(args[:2])
        return original(*args)

    monkeypatch.setattr(builder, "distance_for", count)
    builder.build_candidates(ProcurementPlanRequest.model_validate(d), catalog())
    assert len(calls) == 1


def test_calibrated_marginals_do_not_imply_calibrated_joint_dependence() -> None:
    d = request_dict()
    v = variable("FREIGHT_MULTIPLIER", [1, 2], [0.5, 0.5], calibration="CALIBRATED")
    v["evidence"].update(quality="LICENSED", assumption=False)
    d["scenarios"]["variables"] = [v]
    r = generate_joint_scenarios(ProcurementPlanRequest.model_validate(d))
    assert r.summary.calibration_status == "ASSUMPTION_OR_STRESS"
    d["scenarios"].update(
        dependence_calibration="CALIBRATED", dependence_evidence=deepcopy(v["evidence"])
    )
    r = generate_joint_scenarios(ProcurementPlanRequest.model_validate(d))
    assert r.summary.calibration_status == "CALIBRATED_SCENARIOS"


def test_unsupported_joint_calibration_claim_rejected() -> None:
    d = request_dict()
    d["scenarios"]["dependence_calibration"] = "CALIBRATED"
    with pytest.raises(ValidationError):
        ProcurementPlanRequest.model_validate(d)


def test_operational_port_assumption_cannot_become_fact() -> None:
    from optimization.planning_evidence import port_feasibility

    r, cat = operational_boundary_test()
    d = cat.model_dump(mode="json")
    d["ports"][0]["evidence"]["assumption"] = True
    f = port_feasibility(
        ORIGIN, "TEST-1", r.vessels[0], r.procurement, PlanningCatalog.model_validate(d)
    )
    assert f.status == "UNKNOWN"
