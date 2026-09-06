"""Frozen H10 dry-bulk ensemble. This module never opens fresh evidence files."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from forecasting.seacharter_candidate import (
    EXPECTED_BDI_SHA256,
    LAGS,
    MODEL_NAMES,
    VOLATILITY_WINDOWS,
    BdiDataset,
    _difference,
    _ensemble_predict,
    _inner_weights,
    _metrics,
    _models,
    _rolling_sample_std,
    load_bdi_csv,
)

CANDIDATE_ID = "PANAMAX_PI_H10_V6_4_FROZEN"
EVALUATION_RECEIPT = (
    Path(__file__).resolve().parents[3]
    / "data/incoming/fresh_validation"
    / f"{CANDIDATE_ID}.consumed.json"
)
CUTOFF = date(2019, 7, 31)
HORIZON = 10
EMBARGO = 10
SOURCES = ("HSI", "SI", "PI", "CI")
FEATURES = (
    *(f"{column}_r{lag}" for column in SOURCES for lag in LAGS),
    *(f"PI_vol{window}" for window in VOLATILITY_WINDOWS),
    "PI_HSI",
    "PI_SI",
    "PI_CI",
    "sin_doy",
    "cos_doy",
)
BASELINES = ("zero_return", "historical_mean_return", "momentum_return")


def fingerprint(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


FEATURE_FINGERPRINT = fingerprint(FEATURES)
VALIDATION_PLAN = {
    "candidate_id": CANDIDATE_ID,
    "primary_metric": "MAE_OF_10_SESSION_PI_LOG_RETURN",
    "secondary_metrics": ["RMSE", "DIRECTIONAL_ACCURACY"],
    "baselines": list(BASELINES),
    "persistence_equivalent": "zero_return",
    "strongest_baseline_definition": "Lowest segment MAE among ALL predeclared baselines",
    "promotion_rule": "ML MAE strictly lower than strongest applicable baseline MAE",
    "required_improvement_percentage": None,
    "primary_segment": {"origin_after": "2019-07-31", "target_before": "2020-01-01"},
    "robustness_segment": {"origin_on_or_after": "2020-01-01"},
    "boundary_crossing_targets": "Report separately; excluded from homogeneous segments",
    "pool_segments": False,
    "missing_primary_segment": "INSUFFICIENT_EVIDENCE; do not substitute robustness segment",
    "model_updates_during_evaluation": False,
    "one_use_scope": "One candidate evaluation encompassing both predeclared segments",
    "rights_and_dates_must_be_resolved": True,
}


def validate_history(data: BdiDataset, *, training: bool) -> None:
    if not data.dates or tuple(sorted(set(data.dates))) != data.dates:
        raise ValueError("History must have unique chronological published-session dates.")
    if training and data.dates[-1] > CUTOFF:
        raise ValueError("Post-2019-07-31 observations cannot enter training or development.")
    for name in SOURCES:
        values = data.values[name]
        if len(values) != len(data.dates) or not np.isfinite(values).all() or (values <= 0).any():
            raise ValueError("Dry-bulk indices must be aligned, positive and finite.")


def feature_matrix(data: BdiDataset) -> NDArray[np.float64]:
    """End-of-published-session features, using exactly four source indices."""
    validate_history(data, training=False)
    logs = {name: np.log(data.values[name]) for name in SOURCES}
    columns = [_difference(logs[name], lag) for name in SOURCES for lag in LAGS]
    daily = _difference(logs["PI"], 1)
    columns.extend(_rolling_sample_std(daily, window) for window in VOLATILITY_WINDOWS)
    columns.extend(logs["PI"] - logs[name] for name in ("HSI", "SI", "CI"))
    angle = 2 * np.pi * np.array([d.timetuple().tm_yday for d in data.dates]) / 365.25
    columns.extend((np.sin(angle), np.cos(angle)))
    return np.column_stack(columns).astype(np.float64)


def training_examples(data: BdiDataset) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    validate_history(data, training=True)
    matrix = feature_matrix(data)[60:-HORIZON]
    targets = np.log(data.values["PI"][60 + HORIZON :] / data.values["PI"][60:-HORIZON])
    if len(targets) < 490 or not np.isfinite(matrix).all():
        raise ValueError("Insufficient complete history for frozen development folds.")
    return matrix, targets


def fold_boundaries(count: int) -> tuple[tuple[int, int, int, int], ...]:
    """Four expanding outer folds; inner=40, outer=60, both embargoes=10."""
    first = count - 4 * 70
    if first < 200:
        raise ValueError("Insufficient history for nested development.")
    return tuple(
        (first + k * 70 - 50, first + k * 70, first + k * 70 + 10, first + k * 70 + 70)
        for k in range(4)
    )


def baseline_predictions(data: BdiDataset, positions: NDArray[np.int64]) -> dict[str, Any]:
    daily = np.diff(np.log(data.values["PI"]))
    return {
        "zero_return": np.zeros(len(positions)),
        "historical_mean_return": np.array([daily[: int(p)].mean() * HORIZON for p in positions]),
        "momentum_return": np.array(
            [daily[int(p) - 5 : int(p)].mean() * HORIZON for p in positions]
        ),
    }


def freeze_from_approved_csv(payload: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    """Fit only the approved Mendeley bytes. No fresh-data argument is accepted."""
    if hashlib.sha256(payload).hexdigest() != EXPECTED_BDI_SHA256:
        raise ValueError("Training requires the exact approved Mendeley checksum.")
    loaded = load_bdi_csv(payload)
    data = BdiDataset(
        loaded.dates, {name: loaded.values[name] for name in SOURCES}, loaded.source_sha256
    )
    matrix, target = training_examples(data)
    folds: list[dict[str, Any]] = []
    all_actual: list[float] = []
    all_predicted: list[float] = []
    baseline_values: dict[str, list[float]] = {name: [] for name in BASELINES}
    for inner_end, train_end, start, stop in fold_boundaries(len(target)):
        assert data.dates[60 + inner_end - 1 + HORIZON] < data.dates[60 + inner_end + EMBARGO]
        assert data.dates[60 + train_end - 1 + HORIZON] < data.dates[60 + start]
        weights = _inner_weights(
            matrix[:inner_end],
            target[:inner_end],
            matrix[inner_end + EMBARGO : train_end],
            target[inner_end + EMBARGO : train_end],
        )
        models = {
            name: model.fit(matrix[:train_end], target[:train_end])
            for name, model in _models().items()
        }
        prediction = _ensemble_predict(models, weights, matrix[start:stop])
        baselines = baseline_predictions(data, np.arange(start + 60, stop + 60, dtype=np.int64))
        all_actual.extend(target[start:stop].tolist())
        all_predicted.extend(prediction.tolist())
        for name in BASELINES:
            baseline_values[name].extend(baselines[name].tolist())
        folds.append(
            {
                "fold": len(folds) + 1,
                "inner_train_end_exclusive": inner_end,
                "train_end_exclusive": train_end,
                "validation_start_position": start,
                "validation_stop_exclusive": stop,
                "origin_start": data.dates[60 + start].isoformat(),
                "origin_end": data.dates[60 + stop - 1].isoformat(),
                "last_training_target_date": data.dates[60 + train_end - 1 + HORIZON].isoformat(),
                "weights": weights,
                "model": _metrics(target[start:stop], prediction),
                "baselines": {
                    name: _metrics(target[start:stop], baselines[name]) for name in BASELINES
                },
            }
        )
    average = {
        name: float(np.mean([fold["weights"][name] for fold in folds])) for name in MODEL_NAMES
    }
    weights = {name: weight / sum(average.values()) for name, weight in average.items()}
    fitted = {name: model.fit(matrix, target) for name, model in _models().items()}
    actual = np.array(all_actual)
    metrics = _metrics(actual, np.array(all_predicted))
    baseline_metrics = {
        name: _metrics(actual, np.array(values)) for name, values in baseline_values.items()
    }
    strongest = min(BASELINES, key=lambda name: baseline_metrics[name]["mae"])
    metadata = {
        "candidate_id": CANDIDATE_ID,
        "status": "FROZEN_PENDING_EXTERNAL_VALIDATION",
        "use_status": "RESEARCH_EVALUATION_ONLY",
        "architecture": list(MODEL_NAMES),
        "target": "PI_LOG_RETURN",
        "horizon_published_sessions": HORIZON,
        "embargo_published_sessions": EMBARGO,
        "random_seed": 42,
        "source_indices": list(SOURCES),
        "ordered_features": list(FEATURES),
        "feature_schema_sha256": FEATURE_FINGERPRINT,
        "hyperparameters": {
            name: model.get_params(deep=False)
            for name, model in _models().items()
            if name != "Ridge"
        },
        "ridge": {name: step.get_params(deep=False) for name, step in _models()["Ridge"].steps},
        "training_dataset_sha256": EXPECTED_BDI_SHA256,
        "dataset_doi": "10.17632/t76ckh2ygg.1",
        "licence": "CC-BY-4.0",
        "attribution": (
            "Totakura, Bangar Raju (2020), baltic dry index freight rates47, Mendeley Data, V1."
        ),
        "training_cutoff": CUTOFF.isoformat(),
        "last_training_origin": data.dates[-11].isoformat(),
        "last_training_target": data.dates[-1].isoformat(),
        "training_examples": len(target),
        "dti_excluded": True,
        "cti_excluded": True,
        "external_macro_disabled": True,
        "fresh_evidence_consumed": False,
        "runtime_serving": False,
        "decision_engine_consumption": False,
        "ensemble_weight_procedure": (
            "Mean of four inverse inner-MAE weights (epsilon=1e-6); normalized"
        ),
        "ensemble_weights": weights,
        "calibration": "NONE; no probabilistic calibration or fresh evidence used",
        "validation_plan": VALIDATION_PLAN,
        "validation_plan_sha256": fingerprint(VALIDATION_PLAN),
        "development": {
            "label": "DEVELOPMENT_EVIDENCE_ONLY",
            "fold_count": 4,
            "observations": len(actual),
            "folds": folds,
            "model": metrics,
            "baselines": baseline_metrics,
            "strongest_baseline": strongest,
            "model_minus_baseline_mae": metrics["mae"] - baseline_metrics[strongest]["mae"],
        },
    }
    return metadata, {
        "candidate_id": CANDIDATE_ID,
        "feature_sha256": FEATURE_FINGERPRINT,
        "models": fitted,
        "weights": weights,
    }


def predict_latest(bundle: dict[str, Any], data: BdiDataset) -> float:
    """Offline inference requires 61 published sessions and only the four indices."""
    if (
        bundle.get("candidate_id") != CANDIDATE_ID
        or bundle.get("feature_sha256") != FEATURE_FINGERPRINT
    ):
        raise ValueError("Frozen model feature identity mismatch.")
    matrix = feature_matrix(data)
    if not len(matrix) or not np.isfinite(matrix[-1]).all():
        raise ValueError("At least 61 complete published sessions are required.")
    return float(_ensemble_predict(bundle["models"], bundle["weights"], matrix[-1:])[0])


def claim_future_evaluation(
    *,
    candidate_artifact_sha256: str,
    approved_artifact_sha256: str,
    evidence_sha256: str,
    rights_resolved: bool,
    dates_resolved: bool,
    phase_authorized: bool,
    approved_plan_sha256: str,
) -> None:
    """Reserve one future evaluation durably BEFORE scores; failure never resets it.

    The receipt path must be the fixed candidate receipt in the frozen manifest.
    No real receipt is created during the freeze phase. This function does not score.
    """
    if not (rights_resolved and dates_resolved and phase_authorized):
        raise ValueError(
            "External evaluation remains quarantined pending rights, dates and authorization."
        )
    if candidate_artifact_sha256 != approved_artifact_sha256 or approved_plan_sha256 != fingerprint(
        VALIDATION_PLAN
    ):
        raise ValueError("Frozen artifact or predeclared plan mismatch.")
    for digest in (candidate_artifact_sha256, evidence_sha256):
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("A SHA-256 identity is required.")
    EVALUATION_RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    with EVALUATION_RECEIPT.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(
            {
                "candidate_id": CANDIDATE_ID,
                "status": "CONSUMED_BEFORE_EVALUATION",
                "artifact_sha256": candidate_artifact_sha256,
                "evidence_sha256": evidence_sha256,
                "plan_sha256": approved_plan_sha256,
            },
            stream,
            sort_keys=True,
        )
