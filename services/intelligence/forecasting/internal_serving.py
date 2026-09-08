"""Opt-in internal H10 inference with immutable artifact and archived-input pins."""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import platform
from datetime import UTC, date, datetime, time
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np
from threadpoolctl import threadpool_limits  # type: ignore[import-untyped]

from domain.internal_ml import (
    ForecastServingMetadata,
    InternalMarketRegimeSignal,
    InternalServingRegistryEntry,
    ServingSelection,
    bounded_h10_change,
)
from forecasting.internal_v8_serving import select_v8_signal
from forecasting.panamax_v64 import (
    CANDIDATE_ID,
    CUTOFF,
    FEATURE_FINGERPRINT,
    FEATURES,
    SOURCES,
    predict_latest,
)
from forecasting.seacharter_candidate import EXPECTED_BDI_SHA256, BdiDataset

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = ROOT / "data/reference/freight"
MODEL_SHA = "de6d7bd84af8107c57c8c878e63509cc916f810edf715c5a7bc7fdfc6e48430a"
MANIFEST_SHA = "2f49a3b2bdc44de1f429aec1a89bfa52c91a1d7584d19be64bee2c74cd2d25be"
WINDOW_SHA = "927175a692c4dc5fed2716ee65dc05b5be156207bd3021b582fe873cf928a06c"
INTERNAL_WARNINGS = (
    "INTERNAL ML ONLY; USAGE_RIGHTS_UNRESOLVED for external validation. "
    "Not approved SIH, enterprise, licensed-feed or production ML evidence.",
    "ARCHIVED_MENDELEY_WINDOW_NOT_CURRENT_MARKET: input ends 2019-07-31. "
    "No current-market claim or route-rate conversion is permitted.",
    "H10 means ten published sessions, not calendar days; no target date is invented. "
    "The point forecast has no calibrated quantile distribution.",
)


def selected_internal_model() -> str:
    """The explicit selector wins; legacy true is honored only when it is unset."""
    selected = os.environ.get("TIDEFORGE_INTERNAL_ML_MODEL")
    if selected is not None:
        if selected not in {"off", "v64", "v8"}:
            raise ValueError("TIDEFORGE_INTERNAL_ML_MODEL must be exactly off, v64 or v8.")
        return selected
    return "v64" if (
        os.environ.get("TIDEFORGE_INTERNAL_ML_V64", "false").strip().lower() == "true"
    ) else "off"


def internal_ml_enabled() -> bool:
    return selected_internal_model() != "off"


def baseline_selection(reason: str | None = None) -> ServingSelection:
    return ServingSelection(
        metadata=ForecastServingMetadata(
            serving_mode="OFFICIAL_DEFAULT" if reason is None else "INTERNAL_ENABLED",
            model_id="gradient-boosting-panamax-pi-h14",
            model_status="BASELINE_WINNER",
            serving_status="BASELINE_WINNER"
            if reason is None
            else "ML_INTERNAL_FALLBACK_TO_BASELINE",
            horizon=14,
            target_semantics="OFFICIAL_INDEX_POINTS_PATH_UNCHANGED_NO_REGIME_OVERRIDE",
            internal_only=reason is not None,
            rights_status="RESEARCH_EVALUATION_ONLY"
            if reason is None
            else "USAGE_RIGHTS_UNRESOLVED",
            fallback_status="NONE" if reason is None else "ML_INTERNAL_FALLBACK_TO_BASELINE",
            fallback_reason=reason,
            warnings=()
            if reason is None
            else ("ML_INTERNAL_FALLBACK_TO_BASELINE", *INTERNAL_WARNINGS),
        )
    )


def _verified(path: Path, expected: str) -> bytes:
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("Pinned internal artifact integrity mismatch.")
    return payload


def load_internal_registry() -> InternalServingRegistryEntry:
    entry = InternalServingRegistryEntry.model_validate_json(
        (REFERENCE / "internal_model_registry.json").read_bytes()
    )
    if (entry.artifact_sha256, entry.frozen_manifest_sha256, entry.archived_window_sha256) != (
        MODEL_SHA,
        MANIFEST_SHA,
        WINDOW_SHA,
    ):
        raise ValueError("Internal serving registry differs from approved immutable identities.")
    return entry


def load_internal_bundle() -> dict[str, Any]:
    load_internal_registry()
    metadata = json.loads(_verified(REFERENCE / "panamax_pi_h10_v64_frozen.json", MANIFEST_SHA))
    if (
        metadata["candidate_id"] != CANDIDATE_ID
        or metadata["ordered_features"] != list(FEATURES)
        or metadata["feature_schema_sha256"] != FEATURE_FINGERPRINT
        or metadata["random_seed"] != 42
        or metadata["horizon_published_sessions"] != 10
        or metadata["embargo_published_sessions"] != 10
        or metadata["training_cutoff"] != CUTOFF.isoformat()
        or metadata["training_dataset_sha256"] != EXPECTED_BDI_SHA256
    ):
        raise ValueError("Frozen candidate metadata mismatch.")
    for name, expected in metadata["code_provenance"]["source_sha256"].items():
        if (
            hashlib.sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            != expected
        ):
            raise ValueError("Frozen feature/model source drift.")
    for name, expected in metadata["dependencies"].items():
        if (platform.python_version() if name == "python" else version(name)) != expected:
            raise ValueError("Frozen dependency version drift.")
    payload = _verified(REFERENCE / "models/panamax_pi_h10_v64_frozen.pkl", MODEL_SHA)
    bundle: dict[str, Any] = pickle.loads(payload)  # noqa: S301 -- hard-pinned locally trained bytes
    if (
        bundle["candidate_id"] != CANDIDATE_ID
        or bundle["feature_sha256"] != FEATURE_FINGERPRINT
        or bundle["weights"] != metadata["ensemble_weights"]
        or set(bundle["models"]) != set(metadata["architecture"])
    ):
        raise ValueError("Frozen serialized identity mismatch.")
    for name, model in bundle["models"].items():
        if model.n_features_in_ != 28:
            raise ValueError("Model does not accept the frozen 28-feature schema.")
        actual = (
            {n: m.get_params(deep=False) for n, m in model.steps}
            if name == "Ridge"
            else model.get_params(deep=False)
        )
        expected = metadata["ridge"] if name == "Ridge" else metadata["hyperparameters"][name]
        if actual != expected:
            raise ValueError("Frozen estimator metadata mismatch.")
    return bundle


def load_archived_window() -> BdiDataset:
    window = json.loads(_verified(REFERENCE / "panamax_v64_archived_window.json", WINDOW_SHA))
    if window["source_sha256"] != EXPECTED_BDI_SHA256 or window["licence"] != "CC-BY-4.0":
        raise ValueError("Archived input source identity mismatch.")
    rows = window["rows"]
    if len(rows) != 61 or any(set(r) != {"Date", *SOURCES} for r in rows):
        raise ValueError("Archived window requires exactly 61 four-index sessions.")
    data = BdiDataset(
        tuple(date.fromisoformat(r["Date"]) for r in rows),
        {n: np.array([r[n] for r in rows], dtype=np.float64) for n in SOURCES},
        EXPECTED_BDI_SHA256,
    )
    if data.dates[-1] != CUTOFF:
        raise ValueError("Archived input cannot silently move beyond its declared cutoff.")
    return data


def _select_v64_signal(as_of: datetime) -> ServingSelection:
    """A failed ML attempt leaves the caller's original baseline request intact."""
    if not internal_ml_enabled():
        return baseline_selection()
    try:
        bundle = load_internal_bundle()
        data = load_archived_window()
        origin = datetime.combine(data.dates[-1], time.max, tzinfo=UTC)
        if as_of.utcoffset() is None or origin > as_of:
            raise ValueError("Archived input is not available at the requested decision time.")
        with threadpool_limits(limits=1):
            prediction = predict_latest(bundle, data)
        change = bounded_h10_change(prediction)
        metadata = ForecastServingMetadata(
            serving_mode="INTERNAL_ENABLED",
            model_id=CANDIDATE_ID,
            model_status="INTERNAL_ML_WINNER",
            serving_status="INTERNAL_ML_WINNER",
            horizon=10,
            target_semantics="PI_LOG_RETURN",
            artifact_fingerprint=MODEL_SHA,
            feature_fingerprint=FEATURE_FINGERPRINT,
            internal_only=True,
            rights_status="USAGE_RIGHTS_UNRESOLVED",
            warnings=INTERNAL_WARNINGS,
        )
        signal = InternalMarketRegimeSignal(
            as_of=origin,
            predicted_log_return=prediction,
            bounded_index_change_fraction=change,
            input_sha256=WINDOW_SHA,
            serving=metadata,
        )
        return ServingSelection(metadata=metadata, signal=signal)
    except Exception as exc:
        # Deliberately broad only around optional ML loading/inference. Never swallow
        # errors from the baseline decision engine or alter its feasibility/policy.
        return baseline_selection(f"INTERNAL_MODEL_UNAVAILABLE:{type(exc).__name__}")


def v8_fallback(selection: ServingSelection, reason: str) -> ServingSelection:
    status = (
        "V8_INTERNAL_FALLBACK_TO_V64" if selection.signal is not None
        else "V8_INTERNAL_FALLBACK_TO_BASELINE"
    )
    metadata = ForecastServingMetadata.model_validate({
        **selection.metadata.model_dump(), "requested_model": "v8",
        "serving_status": status, "fallback_status": status, "fallback_reason": reason,
        "warnings": (status, "v8 PI point model was not served.", *selection.metadata.warnings),
    })
    signal = None if selection.signal is None else InternalMarketRegimeSignal.model_validate({
        **selection.signal.model_dump(), "serving": metadata,
    })
    return ServingSelection(metadata=metadata, signal=signal)


def select_forecast_signal(as_of: datetime) -> ServingSelection:
    selected = selected_internal_model()  # Invalid configuration must not silently fall back.
    if selected == "off":
        return baseline_selection()
    if selected == "v64":
        return _select_v64_signal(as_of)
    try:
        return select_v8_signal(as_of)
    except Exception as exc:
        # Only optional v8 inference is guarded; never catch decision-engine failures.
        return select_v8_fallback(as_of, f"V8_MODEL_UNAVAILABLE:{type(exc).__name__}")


def select_v8_fallback(as_of: datetime, reason: str) -> ServingSelection:
    fallback = _select_v64_signal(as_of)
    if fallback.metadata.fallback_reason:
        reason += f";{fallback.metadata.fallback_reason}"
    return v8_fallback(fallback, reason)
