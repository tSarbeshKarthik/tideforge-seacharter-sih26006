"""Internal serving guards; no fresh input or private evaluation is loaded."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from decision import build_historical_regime_signal, load_shock_presets
from decision.engine import _regime_adjustment, _scenario_arrays, evaluate_charter_decision
from decision.serving import evaluate_serving_decision, prepare_serving_request
from domain.decision_intelligence import MarketRegimeMapping
from domain.internal_ml import InternalMarketRegimeSignal, bounded_h10_change
from forecasting import internal_serving as serving
from forecasting.runtime import load_model_registry
from forecasting.seacharter_candidate import BdiDataset
from main import app
from reference_cases import load_tf_rc01_decision_request, run_tf_rc01_decision

AS_OF = datetime(2026, 9, 5, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def default_off(monkeypatch):
    monkeypatch.delenv("TIDEFORGE_INTERNAL_ML_V64", raising=False)


def enable(monkeypatch):
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_V64", "true")


def test_flag_defaults_false_without_reading_any_artifact(monkeypatch):
    monkeypatch.setattr(serving, "load_internal_bundle", lambda: pytest.fail("default touched ML"))
    assert not serving.internal_ml_enabled()
    assert serving.select_forecast_signal(AS_OF).metadata.model_status == "BASELINE_WINNER"


@pytest.mark.parametrize("value", ["false", "0", "yes", "", "unknown"])
def test_only_explicit_true_enables_flag(monkeypatch, value):
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_V64", value)
    assert not serving.internal_ml_enabled()


def test_default_decision_is_exactly_existing_serialized_contract():
    request = load_tf_rc01_decision_request()
    actual = evaluate_serving_decision(request)
    assert actual.model_dump_json() == evaluate_charter_decision(request).model_dump_json()
    assert "forecast_serving" not in actual.model_dump()


def test_internal_flag_selects_exact_h10_identity(monkeypatch):
    enable(monkeypatch)
    selection = serving.select_forecast_signal(AS_OF)
    assert selection.signal is not None
    assert selection.metadata.model_id == "PANAMAX_PI_H10_V6_4_FROZEN"
    assert selection.metadata.serving_status == "INTERNAL_ML_WINNER"
    assert selection.metadata.horizon == 10
    assert selection.metadata.target_semantics == "PI_LOG_RETURN"
    assert selection.metadata.artifact_fingerprint == serving.MODEL_SHA
    assert selection.metadata.feature_fingerprint == serving.FEATURE_FINGERPRINT
    assert selection.metadata.internal_only
    assert selection.metadata.rights_status == "USAGE_RIGHTS_UNRESOLVED"


def test_corrupt_model_bytes_are_rejected_before_deserialization(tmp_path, monkeypatch):
    for name in ("internal_model_registry.json", "panamax_pi_h10_v64_frozen.json"):
        (tmp_path / name).write_bytes((serving.REFERENCE / name).read_bytes())
    (tmp_path / "models").mkdir()
    (tmp_path / "models/panamax_pi_h10_v64_frozen.pkl").write_bytes(b"UNTRUSTED SYNTHETIC TEST")
    monkeypatch.setattr(serving, "REFERENCE", tmp_path)
    monkeypatch.setattr(serving.pickle, "loads", lambda _: pytest.fail("unsafe deserialize"))
    with pytest.raises(ValueError, match="integrity mismatch"):
        serving.load_internal_bundle()


def test_frozen_manifest_pin_cannot_be_replaced_by_registry_edit(tmp_path, monkeypatch):
    entry = json.loads((serving.REFERENCE / "internal_model_registry.json").read_bytes())
    entry["frozen_manifest_sha256"] = "0" * 64
    (tmp_path / "internal_model_registry.json").write_text(json.dumps(entry))
    monkeypatch.setattr(serving, "REFERENCE", tmp_path)
    with pytest.raises(ValueError, match="immutable identities"):
        serving.load_internal_registry()


def test_exact_feature_order_is_enforced(monkeypatch):
    monkeypatch.setattr(serving, "FEATURES", tuple(reversed(serving.FEATURES)))
    with pytest.raises(ValueError, match="metadata mismatch"):
        serving.load_internal_bundle()


def test_dependency_drift_fails_closed(monkeypatch):
    enable(monkeypatch)
    monkeypatch.setattr(serving, "version", lambda _: "changed")
    assert (
        serving.select_forecast_signal(AS_OF).metadata.fallback_status
        == "ML_INTERNAL_FALLBACK_TO_BASELINE"
    )


def test_archived_window_has_only_four_indices_and_approved_source():
    data = serving.load_archived_window()
    assert len(data.dates) == 61
    assert set(data.values) == {"HSI", "SI", "PI", "CI"}
    assert data.dates[-1].isoformat() == "2019-07-31"
    assert data.source_sha256 == serving.EXPECTED_BDI_SHA256


@pytest.mark.parametrize(
    "prediction, expected",
    [
        (0.0, 0.0),
        (math.log(1.1), 0.1),
        (math.log(0.8), -0.2),
        (1000.0, 1.0),
        (-1000.0, -1.0),
    ],
)
def test_regime_mapping_is_deterministic_bounded_and_not_horizon_rescaled(prediction, expected):
    assert bounded_h10_change(prediction) == pytest.approx(expected)
    assert bounded_h10_change(prediction) == bounded_h10_change(prediction)


def test_signal_has_no_route_price_fake_level_or_quantiles(monkeypatch):
    enable(monkeypatch)
    signal = serving.select_forecast_signal(AS_OF).signal
    assert signal is not None
    assert signal.route_rate_conversion_permitted is False
    assert signal.unit == "DIMENSIONLESS_LOG_RETURN"
    assert signal.distribution_status == "UNCALIBRATED_POINT_SIGNAL_NO_QUANTILES"
    assert not any(
        "index_points" in key or "usd" in key or key.startswith("p10")
        for key in signal.model_dump()
    )
    assert "target_date" not in signal.model_dump()  # unknown publication calendar stays unknown


def test_signal_reaches_engine_without_changing_tf_rc01_policy_or_monte_carlo(monkeypatch):
    enable(monkeypatch)
    request = load_tf_rc01_decision_request()
    prepared, selection = prepare_serving_request(request)
    assert isinstance(prepared.market_regime_signal, InternalMarketRegimeSignal)
    assert selection is not None
    assert prepared.model_dump(exclude={"market_regime_signal"}) == request.model_dump(
        exclude={"market_regime_signal"}
    )
    assert prepared.scenario.random_seed == 26006
    assert prepared.scenario.scenario_count == 5000
    assert _regime_adjustment(prepared) == 0  # governed reference mapping is zero
    actual = evaluate_serving_decision(request)
    base = evaluate_charter_decision(request)
    assert actual.selected_strategy == base.selected_strategy
    assert actual.cost_of_waiting == base.cost_of_waiting
    assert actual.scenario_set == base.scenario_set
    assert actual.forecast_serving is not None
    assert actual.decision_ledger_entry is not None
    assert "PANAMAX_PI_H10_V6_4_FROZEN" in actual.decision_ledger_entry.notes


def test_synthetic_nonzero_policy_uses_same_scenarios_except_freight_shift(monkeypatch):
    enable(monkeypatch)
    # Synthetic contract test only; TF-RC01 policy file and default remain untouched.
    request = load_tf_rc01_decision_request().model_copy(
        update={
            "market_regime_mapping": MarketRegimeMapping(
                sensitivity=0.5, maximum_absolute_adjustment_fraction=0.05
            ),
        }
    )
    prepared, _ = prepare_serving_request(request)
    adjustment = _regime_adjustment(prepared)
    assert adjustment == -0.05
    base_arrays = _scenario_arrays(request.scenario, 0)
    shifted = _scenario_arrays(prepared.scenario, adjustment)
    np.testing.assert_allclose(shifted.freight_change, base_arrays.freight_change + adjustment)
    for name in (
        "bunker_change",
        "origin_wait_days",
        "destination_wait_days",
        "open_availability_uniform",
        "fixed_reliability_uniform",
    ):
        np.testing.assert_array_equal(getattr(shifted, name), getattr(base_arrays, name))


@pytest.mark.parametrize("failure", ["missing", "short", "nan", "duplicate", "future"])
def test_invalid_observation_windows_fall_back(monkeypatch, failure):
    enable(monkeypatch)
    data = serving.load_archived_window()
    dates = data.dates
    values = {key: value.copy() for key, value in data.values.items()}
    if failure == "missing":
        del values["CI"]
    elif failure == "short":
        dates = dates[1:]
        values = {key: value[1:] for key, value in values.items()}
    elif failure == "nan":
        values["PI"][-1] = np.nan
    elif failure == "duplicate":
        dates = (*dates[:-1], dates[-2])
    elif failure == "future":
        dates = (*dates[:-1], datetime(2030, 1, 1).date())
    monkeypatch.setattr(
        serving, "load_archived_window", lambda: BdiDataset(dates, values, data.source_sha256)
    )
    selection = serving.select_forecast_signal(AS_OF)
    assert selection.signal is None
    assert selection.metadata.fallback_status == "ML_INTERNAL_FALLBACK_TO_BASELINE"


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_non_finite_model_predictions_fall_back(monkeypatch, bad):
    enable(monkeypatch)
    monkeypatch.setattr(serving, "predict_latest", lambda *_: bad)
    assert serving.select_forecast_signal(AS_OF).metadata.model_status == "BASELINE_WINNER"


def test_model_error_preserves_baseline_decision_and_explains_fallback(monkeypatch):
    enable(monkeypatch)

    def fail():
        raise RuntimeError("synthetic model failure")

    monkeypatch.setattr(serving, "load_internal_bundle", fail)
    request = load_tf_rc01_decision_request()
    result = evaluate_serving_decision(request)
    assert result.selected_strategy == evaluate_charter_decision(request).selected_strategy
    assert result.forecast_serving.serving_status == "ML_INTERNAL_FALLBACK_TO_BASELINE"
    assert result.forecast_serving.fallback_reason == "INTERNAL_MODEL_UNAVAILABLE:RuntimeError"
    assert "ML_INTERNAL_FALLBACK_TO_BASELINE" in result.warnings


@pytest.mark.parametrize("forbidden", ["data/incoming", "private_validation"])
def test_no_fresh_files_or_private_receipts_required(monkeypatch, forbidden):
    enable(monkeypatch)
    read_bytes = Path.read_bytes

    def guarded(path):
        assert forbidden not in path.as_posix()
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", guarded)
    assert serving.select_forecast_signal(AS_OF).signal is not None


def test_registry_eligibility_does_not_promote_official_entry():
    official = load_model_registry()
    internal = serving.load_internal_registry()
    assert len(official.entries) == 1
    assert official.entries[0].promotion_status == "BASELINE_WINNER"
    assert official.experimental_candidates[0].candidate_id == "PANAMAX_PI_H10_V6_3_EXPERIMENTAL"
    assert internal.internal_status == "INTERNAL_ML_WINNER"
    assert internal.internal_serving and not internal.official_serving
    assert internal.external_validation_status == "USAGE_RIGHTS_UNRESOLVED"


def test_internal_api_response_and_server_flag_guard(monkeypatch):
    client = TestClient(app)
    default = client.get("/v1/freight/serving-signal").json()
    assert default["metadata"]["serving_mode"] == "OFFICIAL_DEFAULT"
    enable(monkeypatch)
    internal = client.get("/v1/freight/serving-signal").json()
    assert internal["metadata"]["serving_status"] == "INTERNAL_ML_WINNER"
    decision = client.get("/v1/reference-cases/tf-rc01/decision").json()
    assert decision["forecast_serving"]["model_id"] == serving.CANDIDATE_ID
    assert decision["market_regime_signal"]["route_rate_conversion_permitted"] is False
    # Browser callers cannot supply a forged internal signal, even when enabled.
    request = load_tf_rc01_decision_request().model_dump(mode="json")
    request["market_regime_signal"] = internal["signal"]
    assert client.post("/v1/decisions/charter", json=request).status_code == 422
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_V64", "false")
    assert client.post("/v1/decisions/charter", json=request).status_code == 422


def test_disabling_flag_reverts_reference_result_exactly(monkeypatch):
    before = run_tf_rc01_decision().model_dump_json()
    enable(monkeypatch)
    assert run_tf_rc01_decision().forecast_serving is not None
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_V64", "false")
    assert run_tf_rc01_decision().model_dump_json() == before


def test_original_model_and_input_fingerprints_remain_frozen():
    assert (
        hashlib.sha256(
            (serving.REFERENCE / "panamax_pi_h10_v64_frozen.json").read_bytes()
        ).hexdigest()
        == serving.MANIFEST_SHA
    )
    bundle = serving.load_internal_bundle()
    assert set(bundle["models"]) == {"Ridge", "RandomForest", "ExtraTrees", "HistGradientBoosting"}


def test_official_h14_forecast_semantics_are_unchanged_when_internal_enabled(monkeypatch):
    historical_as_of = datetime(2019, 7, 11, tzinfo=UTC)
    baseline = build_historical_regime_signal(historical_as_of)
    enable(monkeypatch)
    assert build_historical_regime_signal(historical_as_of) == baseline
    assert baseline.promotion_status == "BASELINE_WINNER"


def test_shock_endpoint_preserves_internal_provenance_in_both_results(monkeypatch):
    enable(monkeypatch)
    from domain.decision_intelligence import CharterShockRequest

    request = CharterShockRequest(
        base_request=load_tf_rc01_decision_request(),
        shock=load_shock_presets()["FREIGHT_DROP"],
    )
    response = TestClient(app).post(
        "/v1/decisions/charter/shock", json=request.model_dump(mode="json")
    )
    assert response.status_code == 200
    payload = response.json()
    for key in ("base_result", "shocked_result"):
        assert payload[key]["forecast_serving"]["model_status"] == "INTERNAL_ML_WINNER"
        assert payload[key]["scenario_set"]["random_seed"] == 26006
