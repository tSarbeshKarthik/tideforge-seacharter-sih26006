"""Synthetic v8 integration guards. Private extended observations are not required by CI."""

from __future__ import annotations

import hashlib
import io
import json
import pickle
from datetime import UTC, datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestRegressor

from decision import load_shock_presets
from decision.engine import _regime_adjustment, _scenario_arrays, evaluate_charter_decision
from decision.serving import evaluate_serving_decision, prepare_serving_request
from domain.decision_intelligence import CharterShockRequest, MarketRegimeMapping
from domain.internal_ml import ForecastServingMetadata, InternalMarketRegimeSignal
from forecasting import internal_serving as serving
from forecasting import internal_v8_serving as runtime
from forecasting import panamax_v8 as v8
from forecasting.seacharter_candidate import BdiDataset
from main import app
from reference_cases import load_tf_rc01_decision_request

AS_OF = datetime(2026, 9, 5, 12, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def clear_selectors(monkeypatch):
    monkeypatch.delenv("TIDEFORGE_INTERNAL_ML_MODEL", raising=False)
    monkeypatch.delenv("TIDEFORGE_INTERNAL_ML_V64", raising=False)


@pytest.fixture
def history():
    """Synthetic smooth four-index observations; never real market evidence."""
    t = np.arange(81)
    return BdiDataset(
        tuple(v8.CUTOFF - timedelta(days=80 - i) for i in range(81)),
        {n: np.exp(7 + 0.001 * t + 0.01 * np.sin(t / (5 + k))) for k, n in enumerate(v8.SOURCES)},
        "a" * 64,
    )


@pytest.fixture(scope="module")
def synthetic_forest():
    """180 constant numeric trees to test serving, not a fitted evidence artifact."""
    arrays = {}
    for i in range(180):
        for name, value in {
            "children_left": [-1],
            "children_right": [-1],
            "feature": [-2],
            "threshold": [-2.0],
            "value": [0.12],
        }.items():
            arrays[f"{i}_{name}"] = np.array(value)
    output = io.BytesIO()
    np.savez_compressed(output, **arrays)
    return output.getvalue()


@pytest.fixture
def installed(monkeypatch, history, synthetic_forest):
    manifest = json.loads(runtime.REGISTRY.read_bytes())
    monkeypatch.setattr(runtime, "load_v8", lambda: (manifest, synthetic_forest, history))
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_MODEL", "v8")
    return manifest


@pytest.mark.parametrize(
    "selector,legacy,expected",
    [
        (None, None, "off"),
        (None, "true", "v64"),
        (None, "false", "off"),
        ("off", "true", "off"),
        ("v64", "false", "v64"),
        ("v8", "true", "v8"),
    ],
)
def test_selector_precedence(monkeypatch, selector, legacy, expected):
    if selector is not None:
        monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_MODEL", selector)
    if legacy is not None:
        monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_V64", legacy)
    assert serving.selected_internal_model() == expected


@pytest.mark.parametrize("invalid", ["", "V8", "true", " v8", "v7"])
def test_invalid_selector_rejected_not_fallback(monkeypatch, invalid):
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_MODEL", invalid)
    with pytest.raises(ValueError, match="must be exactly"):
        serving.select_forecast_signal(AS_OF)
    response = TestClient(app).get("/v1/freight/serving-signal")
    assert response.status_code == 503


def test_off_never_reads_optional_models(monkeypatch):
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_MODEL", "off")
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_V64", "true")
    monkeypatch.setattr(serving, "select_v8_signal", lambda *_: pytest.fail("v8 read"))
    monkeypatch.setattr(serving, "load_internal_bundle", lambda: pytest.fail("v64 read"))
    assert serving.select_forecast_signal(AS_OF).metadata.model_status == "BASELINE_WINNER"
    request = load_tf_rc01_decision_request()
    assert evaluate_serving_decision(request).model_dump_json() == (
        evaluate_charter_decision(request).model_dump_json()
    )


def test_v64_selector_equals_legacy_json(monkeypatch):
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_V64", "true")
    legacy = serving.select_forecast_signal(AS_OF).model_dump_json()
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_MODEL", "v64")
    assert serving.select_forecast_signal(AS_OF).model_dump_json() == legacy
    assert "model_generation" not in json.loads(legacy)["metadata"]


def test_v8_scope_and_provenance(installed):
    selection = serving.select_forecast_signal(AS_OF)
    metadata = selection.metadata
    assert metadata.model_status == v8.STATUS
    assert metadata.model_family == "RandomForest" and metadata.model_scope == "POINT_FORECAST_ONLY"
    assert metadata.horizon == v8.HORIZON == v8.EMBARGO == 10
    assert metadata.point_reproduction_status == "REPRODUCED"
    assert metadata.probabilistic_reproduction_status == "NOT_REPRODUCED"
    assert metadata.probabilistic_serving is False
    assert metadata.benchmark_status == "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE"
    assert metadata.training_cutoff == v8.CUTOFF and metadata.archived_context
    assert metadata.official_status == "BASELINE_WINNER"
    assert metadata.rights_status == "USAGE_RIGHTS_UNRESOLVED"
    assert selection.signal.dataset_doi is None
    assert selection.signal.route_rate_conversion_permitted is False
    assert selection.signal.unit == "DIMENSIONLESS_LOG_RETURN"
    payload = selection.model_dump_json().lower()
    assert all(key not in payload for key in ('"p10"', '"p90"', '"q80"', '"interval_coverage"'))
    assert "14 calendar days" in payload and "availability" in payload


def test_exact_28_features_and_pi_only_manifest():
    manifest = json.loads(runtime.REGISTRY.read_bytes())
    expected = [
        *(f"{n}_r{lag}" for n in ("HSI", "SI", "PI", "CI") for lag in (1, 5, 10, 20, 60)),
        "PI_vol10",
        "PI_vol20",
        "PI_vol60",
        "PI_HSI",
        "PI_SI",
        "PI_CI",
        "sin_doy",
        "cos_doy",
    ]
    assert list(v8.FEATURES) == manifest["ordered_features"] == expected
    assert len(expected) == 28
    assert not any("DTI" in n or "CTI" in n or n.startswith("y_") for n in expected)
    assert manifest["source_indices"] == ["HSI", "SI", "PI", "CI"]
    assert manifest["training_examples"] == 2884
    assert manifest["ci_nonpositive_observations"] == 44 and manifest["ci_minimum"] == -372
    assert manifest["ci_quarantined_cells"] == 150
    assert manifest["hyperparameters"].items() >= v8.RF_PARAMETERS.items()
    assert hashlib.sha256(runtime.REGISTRY.read_bytes()).hexdigest() == runtime.REGISTRY_SHA


@pytest.mark.parametrize("level", [0.0, -372.0, 0.000001])
def test_ci_unavailable_no_positive_floor(history, level):
    original_pi = history.values["PI"].copy()
    history.values["CI"][-1] = level
    matrix = v8.feature_matrix(history)
    assert np.isnan(matrix[-1, 15:20]).all() and np.isnan(matrix[-1, 25])
    assert np.isfinite(matrix[-1, :15]).all()
    assert history.values["CI"][-1] == level
    np.testing.assert_array_equal(history.values["PI"], original_pi)


def test_ci_threshold_applies_only_to_derived_ci_features(history):
    history.values["CI"][-1] *= np.exp(2.1)
    matrix = v8.feature_matrix(history)
    assert np.isnan(matrix[-1, 15]) and np.isnan(matrix[-1, 25])
    assert np.isfinite(matrix[-1, 10:15]).all()


@pytest.mark.parametrize("column", ["HSI", "SI", "PI"])
def test_other_indices_must_stay_positive(history, column):
    history.values[column][-1] = 0
    with pytest.raises(ValueError, match="Only CI"):
        v8.feature_matrix(history)


@pytest.mark.parametrize("problem", ["duplicate", "future", "missing", "nan"])
def test_invalid_history_fails(history, problem):
    dates = history.dates
    values = history.values.copy()
    if problem == "duplicate":
        dates = (*dates[:-1], dates[-2])
    elif problem == "future":
        dates = (*dates[:-1], v8.CUTOFF + timedelta(days=1))
    elif problem == "missing":
        values.pop("SI")
    else:
        values["CI"][-1] = np.nan
    with pytest.raises(ValueError):
        v8.feature_matrix(BdiDataset(dates, values, history.source_sha256))


@pytest.mark.parametrize(
    "raw,served,clipped", [(0.2, 0.2, False), (3, 0.5, True), (-3, -0.5, True)]
)
def test_clipping_metadata(installed, monkeypatch, raw, served, clipped):
    installed["training_envelope"] = 0.5
    monkeypatch.setattr(runtime, "predict_forest", lambda *_: np.array([raw]))
    selection = serving.select_forecast_signal(AS_OF)
    metadata = selection.metadata
    assert metadata.raw_prediction == raw and metadata.served_prediction == served
    assert metadata.prediction_clipped is clipped and metadata.training_envelope == 0.5
    assert ("V8_POINT_PREDICTION_CLIPPED" in metadata.warnings) is clipped
    assert selection.signal.predicted_log_return == served


@pytest.mark.parametrize("raw,envelope", [(np.nan, 1), (np.inf, 1), (0, 0), (0, np.inf)])
def test_non_finite_or_invalid_envelope_rejected(raw, envelope):
    with pytest.raises(ValueError):
        v8.clip_prediction(raw, envelope)


@pytest.mark.parametrize(
    "field,value",
    [
        ("probabilistic_serving", True),
        ("model_scope", "DISTRIBUTION"),
        ("model_family", "ExtraTrees"),
        ("horizon", 14),
        ("training_cutoff", "2026-01-01"),
        ("point_reproduction_status", None),
        ("prediction_clipped", True),
    ],
)
def test_provenance_cannot_silently_expand_scope(installed, field, value):
    metadata = serving.select_forecast_signal(AS_OF).metadata.model_dump()
    metadata[field] = value
    with pytest.raises(ValueError):
        ForecastServingMetadata.model_validate(metadata)


def fail_v8(*_):
    raise ValueError("synthetic invalid optional model")


def test_missing_v8_falls_to_valid_frozen_v64(monkeypatch, tmp_path):
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_MODEL", "v8")
    monkeypatch.setattr(runtime, "PRIVATE", tmp_path)
    selection = serving.select_forecast_signal(AS_OF)
    assert selection.metadata.fallback_status == "V8_INTERNAL_FALLBACK_TO_V64"
    assert selection.metadata.model_id == serving.CANDIDATE_ID
    assert selection.signal.serving == selection.metadata
    assert selection.signal.training_cutoff.year == 2019
    assert "model_generation" not in selection.metadata.model_dump()


def test_both_invalid_fall_to_unchanged_baseline(monkeypatch):
    monkeypatch.setenv("TIDEFORGE_INTERNAL_ML_MODEL", "v8")
    monkeypatch.setattr(serving, "select_v8_signal", fail_v8)
    monkeypatch.setattr(serving, "load_internal_bundle", fail_v8)
    selection = serving.select_forecast_signal(AS_OF)
    assert selection.signal is None
    assert selection.metadata.fallback_status == "V8_INTERNAL_FALLBACK_TO_BASELINE"
    request = load_tf_rc01_decision_request()
    assert evaluate_serving_decision(request).selected_strategy == (
        evaluate_charter_decision(request).selected_strategy
    )


def test_invalid_latest_ci_falls_back_not_stale_row(installed, history):
    history.values["CI"][-1] = -372
    assert serving.select_forecast_signal(AS_OF).metadata.fallback_status == (
        "V8_INTERNAL_FALLBACK_TO_V64"
    )


def test_asof_guard_falls_back_to_available_v64(installed):
    selection = serving.select_forecast_signal(datetime(2025, 3, 20, 12, tzinfo=UTC))
    assert selection.metadata.fallback_status == "V8_INTERNAL_FALLBACK_TO_V64"


def test_naive_asof_never_serves_internal_model(installed):
    selection = serving.select_forecast_signal(datetime(2026, 1, 1))
    assert selection.metadata.fallback_status == "V8_INTERNAL_FALLBACK_TO_BASELINE"


def test_v8_never_deserializes_joblib_or_pickle(installed, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Executable model deserialization attempted")

    monkeypatch.setattr(pickle, "loads", forbidden)
    monkeypatch.setattr(pickle, "load", forbidden)
    monkeypatch.setattr(joblib, "load", forbidden)
    assert serving.select_forecast_signal(AS_OF).metadata.model_id == v8.MODEL_ID
    provision_source = (ROOT / "services/intelligence/scripts/provision_internal_v8.py").read_text()
    assert ".fit(matrix, targets)" in provision_source
    assert "joblib.load" not in provision_source and "pickle.load" not in provision_source
    assert "train_final(" not in provision_source and "split_train_test(" not in provision_source


def test_hash_mismatch_rejected_before_reading_model(monkeypatch, tmp_path):
    registry = tmp_path / "registry.json"
    registry.write_text("{}")
    monkeypatch.setattr(runtime, "REGISTRY", registry)
    with pytest.raises(ValueError, match="integrity"):
        runtime.load_v8()


@pytest.mark.parametrize(
    "tamper", [None, "registry.json", "point_forest.npz", "archived_window.json"]
)
def test_private_disk_loader_pins_all_inputs(
    monkeypatch, tmp_path, history, synthetic_forest, tamper
):
    """Synthetic local files exercise the real loader; no supplied models are opened."""
    manifest = json.loads(runtime.REGISTRY.read_bytes())
    window = {
        "source_sha256": v8.DATA_SHA,
        "rights_status": "USAGE_RIGHTS_UNRESOLVED",
        "rows": [
            {"Date": day.isoformat(), **{n: float(history.values[n][i]) for n in v8.SOURCES}}
            for i, day in enumerate(history.dates)
            if i >= len(history.dates) - 61
        ],
    }
    window_bytes = json.dumps(window).encode()
    manifest["artifact_sha256"] = hashlib.sha256(synthetic_forest).hexdigest()
    manifest["archived_window_sha256"] = hashlib.sha256(window_bytes).hexdigest()
    registry_bytes = json.dumps(manifest).encode()
    (tmp_path / "registry.json").write_bytes(registry_bytes)
    (tmp_path / "point_forest.npz").write_bytes(synthetic_forest)
    (tmp_path / "archived_window.json").write_bytes(window_bytes)
    monkeypatch.setattr(runtime, "REGISTRY", tmp_path / "registry.json")
    monkeypatch.setattr(runtime, "REGISTRY_SHA", hashlib.sha256(registry_bytes).hexdigest())
    monkeypatch.setattr(runtime, "PRIVATE", tmp_path)
    if tamper:
        (tmp_path / tamper).write_bytes(b"synthetic corruption")
        with pytest.raises(ValueError, match="integrity"):
            runtime.load_v8()
    else:
        monkeypatch.setattr(joblib, "load", lambda *_: pytest.fail("joblib read"))
        monkeypatch.setattr(pickle, "loads", lambda *_: pytest.fail("pickle read"))
        selection = runtime.select_v8_signal(AS_OF)
        assert selection.metadata.model_id == v8.MODEL_ID


@pytest.mark.parametrize(
    "v64_prediction,expected",
    [
        (0.1, "V8_INTERNAL_FALLBACK_TO_V64"),
        (-0.6, "V8_INTERNAL_FALLBACK_TO_BASELINE"),
    ],
)
def test_incompatible_v8_scenario_obeys_same_fallback_hierarchy(
    installed,
    monkeypatch,
    v64_prediction,
    expected,
):
    from domain.decision_intelligence import CharterDecisionRequest

    monkeypatch.setattr(runtime, "predict_forest", lambda *_: np.array([-0.6]))
    monkeypatch.setattr(serving, "predict_latest", lambda *_: v64_prediction)
    payload = load_tf_rc01_decision_request().model_dump()
    payload["market_regime_mapping"] = MarketRegimeMapping(
        sensitivity=0.5,
        maximum_absolute_adjustment_fraction=0.3,
    )
    payload["scenario"]["freight_rate_change_fraction"] = {
        **payload["scenario"]["freight_rate_change_fraction"],
        "low": -0.9,
        "mode": -0.5,
        "high": 0.1,
    }
    request = CharterDecisionRequest.model_validate(payload)
    prepared, selection = prepare_serving_request(request)
    assert selection.metadata.fallback_status == expected
    if selection.signal is None:
        assert prepared == request
    else:
        assert prepared.market_regime_signal.model_id == serving.CANDIDATE_ID


def test_dependency_drift_fails_closed(monkeypatch):
    monkeypatch.setattr(runtime, "version", lambda _: "0.0.invalid")
    with pytest.raises(ValueError, match="dependency"):
        runtime.load_v8()


def test_numeric_tree_export_matches_sklearn_on_synthetic_data():
    random = np.random.default_rng(26006)
    matrix = random.normal(size=(100, 28))
    target = 0.1 * matrix[:, 0] - 0.2 * matrix[:, 4]
    model = RandomForestRegressor(**v8.RF_PARAMETERS).fit(matrix, target)
    artifact = v8.export_forest(model)
    # Include actual split boundaries: sklearn evaluates float32 input against float64 thresholds.
    probe = random.normal(size=(70, 28))
    tree = model.estimators_[0].tree_
    for row, node in enumerate(np.flatnonzero(tree.feature >= 0)[: len(probe)]):
        probe[row, tree.feature[node]] = tree.threshold[node]
    np.testing.assert_allclose(v8.predict_forest(artifact, probe), model.predict(probe), atol=1e-14)


@pytest.mark.parametrize("problem", ["scope", "cycle", "object", "feature"])
def test_malformed_numeric_tree_rejected(synthetic_forest, problem):
    with np.load(io.BytesIO(synthetic_forest), allow_pickle=False) as source:
        arrays = {n: source[n] for n in source.files}
    if problem == "scope":
        arrays["HSI_model"] = np.array([1])
    elif problem == "object":
        arrays["0_value"] = np.array(["untrusted"], dtype=object)
    else:
        arrays["0_children_left"] = np.array([0])
        arrays["0_children_right"] = np.array([0])
        arrays["0_feature"] = np.array([99 if problem == "feature" else 0])
    output = io.BytesIO()
    np.savez(output, **arrays)
    with pytest.raises(ValueError):
        v8.predict_forest(output.getvalue(), np.zeros((1, 28)))


def test_v8_api_and_client_signal_rejection(installed):
    client = TestClient(app)
    response = client.get("/v1/freight/serving-signal")
    assert response.status_code == 200
    payload = response.json()
    assert payload["metadata"]["model_scope"] == "POINT_FORECAST_ONLY"
    assert payload["metadata"]["probabilistic_serving"] is False
    request = load_tf_rc01_decision_request().model_dump(mode="json")
    request["market_regime_signal"] = payload["signal"]
    assert client.post("/v1/decisions/charter", json=request).status_code == 422
    with pytest.raises(ValueError):
        InternalMarketRegimeSignal.model_validate({**payload["signal"], "dataset_doi": "fake"})


def test_v8_risk_parameters_and_reference_economics_unchanged(installed):
    request = load_tf_rc01_decision_request()
    original = request.model_dump()
    prepared, selection = prepare_serving_request(request)
    actual = prepared.model_dump()
    actual["market_regime_signal"] = original["market_regime_signal"]
    assert actual == original
    assert request.market_regime_mapping.sensitivity == 0
    assert request.market_regime_mapping.maximum_absolute_adjustment_fraction == 0
    assert _regime_adjustment(prepared) == 0
    result = evaluate_serving_decision(request)
    baseline = evaluate_charter_decision(request)
    assert result.selected_strategy == baseline.selected_strategy
    assert result.alternatives == baseline.alternatives
    assert result.cost_of_waiting == baseline.cost_of_waiting
    assert result.forecast_serving == selection.metadata


def test_nonzero_governed_adapter_changes_only_freight_component(installed):
    request = load_tf_rc01_decision_request()
    request = request.model_copy(
        update={
            "market_regime_mapping": MarketRegimeMapping(
                sensitivity=0.2,
                maximum_absolute_adjustment_fraction=0.05,
            )
        }
    )
    prepared, _ = prepare_serving_request(request)
    original_arrays = _scenario_arrays(request.scenario, 0)
    adjustment = _regime_adjustment(prepared)
    served_arrays = _scenario_arrays(prepared.scenario, adjustment)
    assert adjustment > 0
    np.testing.assert_allclose(
        served_arrays.freight_change, original_arrays.freight_change + adjustment
    )
    # All non-freight random futures remain common and untouched.
    for key in original_arrays.__dataclass_fields__:
        if key not in {"freight_change", "fingerprint"}:
            np.testing.assert_array_equal(
                getattr(original_arrays, key), getattr(served_arrays, key)
            )


def test_shock_preserves_v8_point_provenance(installed):
    request = CharterShockRequest(
        base_request=load_tf_rc01_decision_request(),
        shock=load_shock_presets()["FREIGHT_DROP"],
    )
    response = TestClient(app).post(
        "/v1/decisions/charter/shock", json=request.model_dump(mode="json")
    )
    assert response.status_code == 200
    for key in ("base_result", "shocked_result"):
        result = response.json()[key]
        assert result["forecast_serving"]["probabilistic_serving"] is False
        assert result["scenario_set"]["random_seed"] == 26006


@pytest.mark.parametrize(
    "path,expected",
    [
        (
            "services/intelligence/forecasting/panamax_v64.py",
            "a1adff792b96ec3baac74f0e90d807eb3c3c9e9a6e99949ca67d1be1e77cf139",
        ),
        (
            "services/intelligence/forecasting/seacharter_candidate.py",
            "2d73fa43dda69a3ec7fe9d312cb181ee4adf8a2002f3cdfcec9a31eeca0a20ea",
        ),
        (
            "services/intelligence/decision/engine.py",
            "4c196043dce9b8a17efdecbc47cb85ec85187db257b707af90e03cb69d492baf",
        ),
        (
            "data/reference/freight/model_registry.json",
            "31736485a1dc7853a109cb0ba9defb1d8b57bbe1540f4977e3e879cc83520ed1",
        ),
        (
            "data/reference/decision/policy-profiles-v1.json",
            "550d4353b2444aa0d40d7423fd9ee1799fd8e5cac774962fc94dad1ea23464e0",
        ),
        (
            "data/reference/decision/shock-presets-v1.json",
            "7f5941a07f2c810b1746cffee070f8d05786b5923938922e863c2b79941a84ab",
        ),
        (
            "apps/web/src/components/landing/landing-page.tsx",
            "c319071a04578ffc3bbf3ebe06f82d2eec17ce8fe7a2a0c526e65060972e0b6f",
        ),
        (
            "apps/web/src/components/landing/landing.module.css",
            "95fcaf48d7c9cf903b4c5c84393efa982b267a81c6f7ba1cce7377ca61ef0fa3",
        ),
        (
            "apps/web/src/components/demo-views.tsx",
            "00605975c3f2ce75233f6fb6e0f35c19af8132ba1e771201b79997aced405b30",
        ),
        (
            "apps/web/src/components/operations.module.css",
            "7680cc0ac9b834baf76e04db58b9b384ab1de7b0101722a231c256179faa552c",
        ),
        (
            "apps/web/src/components/app-shell.tsx",
            "31d910d95aa59701ba3e4cea598a5163058e085b9759499b982967ade9a97564",
        ),
    ],
)
def test_frozen_baseline_v64_risk_engine_and_visual_surfaces_unchanged(path, expected):
    # Presentation pins include explicit product modes and the accessible evidence dialog.
    # Frozen reference views, landing and visual CSS remain byte-identical.
    # Registry pin includes only the experimental evaluation's canonical LF hash correction.
    # Frozen model, economics, CSS and decision-policy identities have not changed.
    normalized = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(normalized).hexdigest() == expected


@pytest.mark.parametrize(
    "path,expected",
    [
        (
            "services/intelligence/forecasting/panamax_v8.py",
            "fead9cc5c5b4a608106f7eb72388ae8f749175097c8631b6431867d2dbe2ef75",
        ),
        (
            "data/reference/freight/internal_v8_point_registry.json",
            "605a7dbfa1823e3543cd5a84dadb08d02118292a639e0cebd7b08729ccc1978f",
        ),
        (
            "data/reference/scenarios/tf-rc01-base-v1-result.json",
            "3c01c3ac7797376448008957b23f7f4ed0cac2a550a5587e8768dde068ad7215",
        ),
        (
            "data/reference/scenarios/tf-rc01-decision-v1-input.json",
            "3351672ac4f941cada0800f13ed5f3bdd153810f7c8343449a8463551f080cab",
        ),
        (
            "data/reference/scenarios/tf-rc01-decision-v1-result-summary.json",
            "f379537182232ab85ea27f7d921ef5ff861efe9a8b778d5ea298a454a3d7fd0d",
        ),
    ],
)
def test_forecast_first_alignment_cannot_change_model_economics_or_impact(path, expected):
    normalized = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(normalized).hexdigest() == expected
