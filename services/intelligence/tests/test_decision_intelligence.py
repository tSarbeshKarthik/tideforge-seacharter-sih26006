"""Quantitative, deterministic charter-decision intelligence tests."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path
from time import perf_counter

import numpy as np
import pytest
from fastapi.testclient import TestClient

from decision import (
    apply_shock,
    build_historical_regime_signal,
    compare_market_direction,
    cvar95,
    evaluate_charter_decision,
    evaluate_historical_decision_replay,
    evaluate_shock,
    load_objective_policies,
    load_shock_presets,
)
from domain.decision_intelligence import (
    CharterDecisionRequest,
    CharterShockRequest,
    DecisionEngineStatus,
    MarketRegimeSignal,
    ShockOverlay,
    TriangularAssumption,
)
from domain.enums import DecisionRecommendation, FeasibilityStatus, RiskProfile
from main import app
from reference_cases import load_tf_rc01_decision_request, run_tf_rc01_decision

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _request() -> CharterDecisionRequest:
    base = load_tf_rc01_decision_request()
    candidate = base.candidates[0].model_copy(
        update={
            "feasibility_status": FeasibilityStatus.FEASIBLE,
            "feasibility_warnings": (),
        }
    )
    return base.model_copy(update={"candidates": (candidate,)})


def _constant(value: float, unit: str) -> TriangularAssumption:
    return TriangularAssumption(low=value, mode=value, high=value, unit=unit)


def _constant_request(
    *, committed_rate: float = 10.0, open_rate: float = 20.0
) -> CharterDecisionRequest:
    request = _request()
    scenario = request.scenario.model_copy(
        update={
            "scenario_count": 100,
            "freight_rate_change_fraction": _constant(0.0, "FRACTION"),
            "bunker_price_change_fraction": _constant(0.0, "FRACTION"),
            "origin_wait_days": _constant(0.0, "DAYS"),
            "destination_wait_days": _constant(0.0, "DAYS"),
            "loading_productivity_multiplier": _constant(1.0, "MULTIPLIER"),
            "discharge_productivity_multiplier": _constant(1.0, "MULTIPLIER"),
            "schedule_delay_days": _constant(0.0, "DAYS"),
            "vessel_availability_probability": 1.0,
            "fixed_capacity_reliability": 1.0,
        }
    )
    candidate = request.candidates[0].model_copy(
        update={
            "committed_rate_usd_per_mt": committed_rate,
            "open_market_rate_usd_per_mt": open_rate,
            "base_non_freight_cost_usd": 200.0,
            "base_bunker_cost_usd": 100.0,
            "time_cost_usd_per_day": 0.0,
        }
    )
    policy = request.objective_policy.model_copy(
        update={
            "cvar95_excess_weight": 0.0,
            "delay_penalty_usd_per_day": 0.0,
            "shortfall_penalty_usd_per_mt": 0.0,
            "conditional_feasibility_penalty_usd": 0.0,
            "unknown_feasibility_penalty_usd": 0.0,
        }
    )
    return request.model_copy(
        update={
            "required_cargo_mt": 1000.0,
            "scenario": scenario,
            "candidates": (candidate,),
            "objective_policy": policy,
            "fixation_fraction_grid": (0.0, 1.0),
            "cost_threshold_usd": 15000.0,
        }
    )


def test_seed_reproduces_scenario_fingerprint_and_full_result() -> None:
    request = _request()
    first = evaluate_charter_decision(request)
    second = evaluate_charter_decision(request)
    assert first == second
    assert first.scenario_set.scenario_set_fingerprint == (
        second.scenario_set.scenario_set_fingerprint
    )


def test_every_strategy_uses_common_random_numbers() -> None:
    result = evaluate_charter_decision(_request())
    fingerprints = {
        item.scenario_set_fingerprint
        for item in (result.selected_strategy, *result.alternatives)
        if item is not None
    }
    assert fingerprints == {result.scenario_set.scenario_set_fingerprint}
    assert result.scenario_set.common_random_numbers is True


def test_cvar95_is_mean_of_worst_five_percent() -> None:
    assert cvar95(np.arange(1.0, 101.0)) == pytest.approx(98.0)
    with pytest.raises(ValueError, match="one-dimensional"):
        cvar95(np.array([], dtype=np.float64))


def test_expected_cost_tail_metrics_and_threshold_are_exact() -> None:
    selected = evaluate_charter_decision(_constant_request()).selected_strategy
    assert selected is not None
    assert selected.expected_total_cost_usd == pytest.approx(10300.0)
    assert selected.median_total_cost_usd == pytest.approx(10300.0)
    assert selected.p90_total_cost_usd == pytest.approx(10300.0)
    assert selected.p95_total_cost_usd == pytest.approx(10300.0)
    assert selected.cvar95_total_cost_usd == pytest.approx(10300.0)
    assert selected.probability_cost_threshold_exceeded == 0.0


def test_cost_of_waiting_uses_paired_scenario_differences() -> None:
    waiting = evaluate_charter_decision(_constant_request()).cost_of_waiting
    assert waiting is not None
    assert waiting.expected_benefit_from_waiting_usd == 0.0
    assert waiting.expected_downside_from_waiting_usd == pytest.approx(10000.0)
    assert waiting.downside_tail_exposure_usd == pytest.approx(10000.0)
    assert waiting.expected_cost_difference_usd == pytest.approx(10000.0)
    assert waiting.risk_adjusted_value_of_waiting_usd == pytest.approx(-10000.0)


def test_fix_and_wait_are_selected_from_costs_not_labels() -> None:
    fix = evaluate_charter_decision(_constant_request(committed_rate=10.0, open_rate=20.0))
    wait = evaluate_charter_decision(_constant_request(committed_rate=20.0, open_rate=10.0))
    assert (fix.recommendation, fix.fixation_fraction) == (
        DecisionRecommendation.FIX,
        1.0,
    )
    assert (wait.recommendation, wait.fixation_fraction) == (
        DecisionRecommendation.WAIT,
        0.0,
    )


def test_partial_fix_can_win_from_capacity_tail_diversification() -> None:
    request = _request()
    scenario = request.scenario.model_copy(
        update={
            "vessel_availability_probability": 0.8,
            "fixed_capacity_reliability": 0.8,
        }
    )
    candidate = request.candidates[0].model_copy(
        update={
            "committed_rate_usd_per_mt": 12.0,
            "open_market_rate_usd_per_mt": 12.0,
        }
    )
    policy = request.objective_policy.model_copy(
        update={"cvar95_excess_weight": 0.5, "shortfall_penalty_usd_per_mt": 20.0}
    )
    result = evaluate_charter_decision(
        request.model_copy(
            update={"scenario": scenario, "candidates": (candidate,), "objective_policy": policy}
        )
    )
    assert result.recommendation == DecisionRecommendation.PARTIAL_FIX
    assert result.fixation_fraction == 0.8


def test_search_uses_exact_configured_fixation_grid() -> None:
    request = _request().model_copy(
        update={"fixation_fraction_grid": (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)}
    )
    result = evaluate_charter_decision(request)
    assert result.evaluated_strategy_count == 6
    observed = {
        item.fixation_fraction
        for item in (result.selected_strategy, *result.alternatives)
        if item is not None
    }
    assert observed <= set(request.fixation_fraction_grid)


def test_rejected_candidate_never_wins_and_all_rejected_fails_closed() -> None:
    request = _request()
    rejected = request.candidates[0].model_copy(
        update={
            "candidate_id": "REJECTED-CANDIDATE",
            "committed_rate_usd_per_mt": 0.01,
            "open_market_rate_usd_per_mt": 0.01,
            "feasibility_status": FeasibilityStatus.REJECTED,
            "feasibility_warnings": ("Hard berth constraint failed.",),
        }
    )
    mixed = evaluate_charter_decision(
        request.model_copy(update={"candidates": (*request.candidates, rejected)})
    )
    assert mixed.selected_strategy is not None
    assert mixed.selected_strategy.candidate_id != rejected.candidate_id
    blocked = evaluate_charter_decision(request.model_copy(update={"candidates": (rejected,)}))
    assert blocked.status == DecisionEngineStatus.NO_EXECUTABLE_STRATEGY
    assert blocked.recommendation is None


@pytest.mark.parametrize(
    ("status", "penalty_field"),
    [
        (FeasibilityStatus.CONDITIONAL, "conditional_feasibility_penalty_usd"),
        (FeasibilityStatus.UNKNOWN, "unknown_feasibility_penalty_usd"),
    ],
)
def test_non_final_feasibility_is_preserved_with_visible_penalty(
    status: FeasibilityStatus, penalty_field: str
) -> None:
    request = _request()
    candidate = request.candidates[0].model_copy(
        update={"feasibility_status": status, "feasibility_warnings": ("Caveat retained.",)}
    )
    result = evaluate_charter_decision(request.model_copy(update={"candidates": (candidate,)}))
    assert result.selected_strategy is not None
    assert result.selected_strategy.feasibility_status == status
    assert result.selected_strategy.score.feasibility_penalty_usd == getattr(
        request.objective_policy, penalty_field
    )


def test_alternatives_are_ranked_by_transparent_objective() -> None:
    result = evaluate_charter_decision(_request())
    values = [
        item.score.total_objective_usd
        for item in (result.selected_strategy, *result.alternatives)
        if item is not None
    ]
    assert values == sorted(values)


def test_policy_profiles_are_external_complete_and_ordered() -> None:
    profiles = load_objective_policies()
    assert set(profiles) == set(RiskProfile)
    assert (
        profiles[RiskProfile.COST_FOCUSED].cvar95_excess_weight
        < profiles[RiskProfile.BALANCED].cvar95_excess_weight
        < profiles[RiskProfile.SUPPLY_SECURITY].cvar95_excess_weight
    )
    assert all(item.classification == "POLICY_CONFIGURATION" for item in profiles.values())


def test_named_shock_configuration_is_explicit_and_complete() -> None:
    presets = load_shock_presets()
    assert set(presets) == {
        "FUEL_SURGE",
        "PORT_CONGESTION",
        "FREIGHT_SURGE",
        "FREIGHT_DROP",
        "SUPPLY_TIGHTNESS",
        "CYCLONE_DISRUPTION",
    }
    assert all(item.classification == "SCENARIO_ASSUMPTION" for item in presets.values())
    opportunity = presets["FREIGHT_DROP"]
    assert opportunity.changes.freight_rate_change_addition == -0.4
    assert opportunity.changes.vessel_availability_probability_addition == 0.1
    assert "HYPOTHETICAL STRESS/OPPORTUNITY SCENARIO" in opportunity.description
    assert "not a forecast or current market condition" in opportunity.description

    result = evaluate_shock(
        CharterShockRequest(
            base_request=load_tf_rc01_decision_request(),
            shock=opportunity,
        )
    )
    assert result.base_result.recommendation == DecisionRecommendation.FIX
    assert result.base_result.fixation_fraction == 1.0
    assert result.shocked_result.recommendation == DecisionRecommendation.PARTIAL_FIX
    assert result.shocked_result.fixation_fraction == 0.8
    assert result.decision_changed is True


def test_shock_changes_only_declared_variable_and_fingerprint() -> None:
    request = _request()
    shock = load_shock_presets()["FUEL_SURGE"]
    shocked, changed = apply_shock(request, shock)
    assert changed == ("bunker_price_change_fraction",)
    original = request.scenario.model_dump()
    updated = shocked.scenario.model_dump()
    differing = {key for key in original if original[key] != updated[key]}
    assert differing == {"bunker_price_change_fraction"}
    result = evaluate_shock(CharterShockRequest(base_request=request, shock=shock))
    assert result.base_result.scenario_set.random_seed == (
        result.shocked_result.scenario_set.random_seed
    )
    assert (
        result.base_result.scenario_set.scenario_set_fingerprint
        != result.shocked_result.scenario_set.scenario_set_fingerprint
    )


def test_freight_shock_can_change_recommendation() -> None:
    base = _constant_request(committed_rate=14.0, open_rate=10.0)
    shock = ShockOverlay.model_validate(
        {
            "shock_type": "FREIGHT_SURGE",
            "description": "Synthetic test overlay.",
            "changes": {"freight_rate_change_addition": 0.6},
        }
    )
    result = evaluate_shock(CharterShockRequest(base_request=base, shock=shock))
    assert result.base_result.recommendation == DecisionRecommendation.WAIT
    assert result.shocked_result.recommendation == DecisionRecommendation.FIX
    assert result.decision_changed is True


def test_historical_signal_preserves_index_semantics_and_lineage() -> None:
    signal = build_historical_regime_signal(datetime(2019, 7, 11, tzinfo=UTC))
    assert signal.unit == "INDEX_POINTS"
    assert signal.route_rate_conversion_permitted is False
    assert signal.promotion_status == "BASELINE_WINNER"
    assert signal.dataset_doi == "https://doi.org/10.17632/t76ckh2ygg.1"
    assert signal.current_index_points == 1881.0


def test_decision_request_rejects_future_market_signal() -> None:
    request = _request()
    future_signal = MarketRegimeSignal(
        as_of=datetime(2026, 9, 6, tzinfo=UTC),
        target_date=datetime(2026, 9, 20, tzinfo=UTC),
        current_index_points=1000.0,
        p10_index_points=900.0,
        p25_index_points=950.0,
        p50_index_points=1000.0,
        p75_index_points=1050.0,
        p90_index_points=1100.0,
        dataset_id="SYNTHETIC-INDEX-TEST",
        dataset_version="1.0",
        dataset_doi="NOT_APPLICABLE_SYNTHETIC_TEST",
    )
    with pytest.raises(ValueError, match="newer than decision as-of"):
        CharterDecisionRequest.model_validate(
            request.model_copy(update={"market_regime_signal": future_signal}).model_dump()
        )


def test_historical_replay_is_point_in_time_safe_and_direction_only() -> None:
    request = _request().model_copy(
        update={
            "as_of": datetime(2019, 7, 11, tzinfo=UTC),
            "review_at": datetime(2019, 7, 18, tzinfo=UTC),
            "delivery_deadline": datetime(2019, 8, 31, tzinfo=UTC),
        }
    )
    result = evaluate_historical_decision_replay(request)
    assert result.market_regime_signal is not None
    replay = compare_market_direction(
        result.market_regime_signal,
        realized_date=date(2019, 7, 31),
        realized_index_points=1900.0,
    )
    assert replay.comparison_type == "MARKET_DIRECTION / REGIME REPLAY"
    assert replay.route_freight_evidence is False
    with pytest.raises(ValueError, match="point-in-time-safe"):
        build_historical_regime_signal(datetime(2019, 1, 1, tzinfo=UTC))

    response = TestClient(app).post(
        "/v1/decisions/charter/historical-replay",
        json=request.model_dump(mode="json"),
    )
    assert response.status_code == 200
    assert response.json()["market_regime_signal"]["unit"] == "INDEX_POINTS"


def test_explanation_and_scenario_impact_are_deterministic_and_bounded() -> None:
    first = evaluate_charter_decision(_request())
    second = evaluate_charter_decision(_request())
    assert first.explanation == second.explanation
    assert {item.factor_id for item in first.explanation} >= {
        "CVAR95_VS_WAIT",
        "EXPECTED_COST_VS_WAIT",
        "LATE_DELIVERY_RISK_VS_WAIT",
        "OPEN_MARKET_EXPOSURE",
    }
    assert first.impact == second.impact
    assert first.impact is not None
    assert first.impact.classification == "SCENARIO_ESTIMATED_IMPACT"
    assert first.impact.verified_realized_savings is False


def test_tf_rc01_retains_prototype_warning_and_reference_economics() -> None:
    request = load_tf_rc01_decision_request()
    result = run_tf_rc01_decision()
    assert request.required_cargo_mt == 75000.0
    assert request.candidates[0].base_bunker_cost_usd == pytest.approx(328428.17210457)
    assert request.candidates[0].base_non_freight_cost_usd == 230000.0
    assert result.status == DecisionEngineStatus.DECIDED
    assert result.decision_use_status == "PROTOTYPE_DECISION_SUPPORT_ONLY"
    assert result.operationally_executable is False
    assert request.objective_policy == load_objective_policies()[RiskProfile.BALANCED]
    assert result.warnings[0] == (
        "Prototype decision scenario — not an actual SAIL chartering recommendation "
        "or verified savings claim."
    )


def test_tf_rc01_checked_summary_matches_recomputation_and_input_checksum() -> None:
    input_path = (
        REPOSITORY_ROOT / "data" / "reference" / "scenarios" / "tf-rc01-decision-v1-input.json"
    )
    summary = json.loads(
        (
            REPOSITORY_ROOT
            / "data"
            / "reference"
            / "scenarios"
            / "tf-rc01-decision-v1-result-summary.json"
        ).read_text(encoding="utf-8")
    )
    result = run_tf_rc01_decision()
    selected = result.selected_strategy
    assert selected is not None
    assert summary["input_sha256"] == hashlib.sha256(input_path.read_bytes()).hexdigest()
    assert summary["policy_configuration_sha256"] == hashlib.sha256(
        (
            REPOSITORY_ROOT
            / "data"
            / "reference"
            / "decision"
            / "policy-profiles-v1.json"
        ).read_bytes()
    ).hexdigest()
    assert summary["shock_configuration_sha256"] == hashlib.sha256(
        (
            REPOSITORY_ROOT
            / "data"
            / "reference"
            / "decision"
            / "shock-presets-v1.json"
        ).read_bytes()
    ).hexdigest()
    assert summary["scenario_set_fingerprint"] == (result.scenario_set.scenario_set_fingerprint)
    assert summary["recommendation"] == result.recommendation
    assert summary["selected_strategy_id"] == selected.strategy_id
    assert summary["total_objective_usd"] == selected.score.total_objective_usd


def test_decision_and_shock_api_contracts() -> None:
    client = TestClient(app)
    request = _constant_request()
    response = client.post("/v1/decisions/charter", json=request.model_dump(mode="json"))
    assert response.status_code == 200
    assert response.json()["recommendation"] == "FIX"
    shock = load_shock_presets()["FUEL_SURGE"]
    response = client.post(
        "/v1/decisions/charter/shock",
        json=CharterShockRequest(base_request=request, shock=shock).model_dump(mode="json"),
    )
    assert response.status_code == 200
    assert response.json()["changed_variables"] == ["bunker_price_change_fraction"]


def test_reference_decision_api_and_interactive_performance() -> None:
    started = perf_counter()
    result = run_tf_rc01_decision()
    elapsed = perf_counter() - started
    assert result.scenario_set.scenario_count == 5000
    assert elapsed < 2.0
    response = TestClient(app).get("/v1/reference-cases/tf-rc01/decision")
    assert response.status_code == 200
    assert response.json()["scenario_set"]["scenario_count"] == 5000
