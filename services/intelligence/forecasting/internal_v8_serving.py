"""Opt-in archived v8 PI point inference; fixed paths, hard pins, numeric NPZ only."""

from __future__ import annotations

import hashlib
import json
import platform
from datetime import UTC, date, datetime, time
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np

from domain.internal_ml import (
    ForecastServingMetadata,
    InternalMarketRegimeSignal,
    ServingSelection,
    bounded_h10_change,
)
from forecasting.panamax_v8 import (
    CUTOFF,
    DATA_SHA,
    FEATURES,
    MODEL_ID,
    PIPELINE_VERSION,
    SOURCES,
    STATUS,
    clip_prediction,
    feature_matrix,
    predict_forest,
)
from forecasting.panamax_v64 import FEATURE_FINGERPRINT
from forecasting.seacharter_candidate import BdiDataset

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / "data/incoming/internal_models/v8"
REGISTRY = ROOT / "data/reference/freight/internal_v8_point_registry.json"
REGISTRY_SHA = "605a7dbfa1823e3543cd5a84dadb08d02118292a639e0cebd7b08729ccc1978f"
WARNINGS = (
    "ARCHIVED MARKET CONTEXT; EXTENDED-HISTORY INTERNAL MODEL. Observations end 2025-03-20.",
    "USAGE_RIGHTS_UNRESOLVED; internal only, not current Baltic, live or production evidence. "
    "The older Mendeley licence does not establish rights for this extended dataset.",
    "POINT_FORECAST_REPRODUCED; PROBABILISTIC_CALIBRATION_NOT_REPRODUCED. "
    "No v8 intervals or calibration are served; official status remains BASELINE_WINNER.",
    "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE; approved point reproduction is approximate, not exact.",
    "H10 means ten published observations, not calendar days. Last gap is 14 calendar days "
    "(2025-03-06 to 2025-03-20); no future target date is invented.",
    "End-of-session availability is an archival assumption, not a verified publication timestamp. "
    "A PI log return is not USD/MT; Monte Carlo uncertainty is a separate scenario assumption.",
)


def verified(path: Path, digest: str) -> bytes:
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("v8 pinned local artifact integrity mismatch.")
    return payload


def load_v8() -> tuple[dict[str, Any], bytes, BdiDataset]:
    manifest = json.loads(verified(REGISTRY, REGISTRY_SHA))
    expected = {
        "model_id": MODEL_ID,
        "status": STATUS,
        "model_family": "RandomForest",
        "model_scope": "POINT_FORECAST_ONLY",
        "ordered_features": list(FEATURES),
        "feature_fingerprint": FEATURE_FINGERPRINT,
        "pipeline_version": PIPELINE_VERSION,
        "horizon": 10,
        "embargo": 10,
        "training_cutoff": CUTOFF.isoformat(),
        "training_data_sha256": DATA_SHA,
        "probabilistic_serving": False,
    }
    if any(manifest.get(k) != v for k, v in expected.items()):
        raise ValueError("v8 registry schema/scope mismatch.")
    for name, digest in manifest["implementation_sha256"].items():
        source = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(source).hexdigest() != digest:
            raise ValueError("v8 feature/forest implementation drift.")
    # pandas is needed only for the exact offline refit, not numeric-tree serving.
    for name, expected_version in manifest["dependencies"].items():
        if name == "pandas":
            continue
        actual = platform.python_version() if name == "python" else version(name)
        if actual != expected_version:
            raise ValueError("v8 pinned dependency version drift.")
    artifact = verified(PRIVATE / "point_forest.npz", manifest["artifact_sha256"])
    window = json.loads(
        verified(
            PRIVATE / "archived_window.json",
            manifest["archived_window_sha256"],
        )
    )
    rows = window["rows"]
    if (
        window["source_sha256"] != DATA_SHA
        or window["rights_status"] != "USAGE_RIGHTS_UNRESOLVED"
        or len(rows) != 61
        or any(set(r) != {"Date", *SOURCES} for r in rows)
    ):
        raise ValueError("v8 archived input identity mismatch.")
    data = BdiDataset(
        tuple(date.fromisoformat(r["Date"]) for r in rows),
        {n: np.array([r[n] for r in rows], dtype=np.float64) for n in SOURCES},
        DATA_SHA,
    )
    if data.dates[-1] != CUTOFF:
        raise ValueError("v8 archived cutoff cannot silently change.")
    return manifest, artifact, data


def select_v8_signal(as_of: datetime) -> ServingSelection:
    manifest, artifact, data = load_v8()
    origin = datetime.combine(CUTOFF, time.max, tzinfo=UTC)
    if as_of.utcoffset() is None or origin > as_of:
        raise ValueError("v8 archived input unavailable at requested decision time.")
    # Never walk backwards to hide an invalid latest feature row.
    matrix = feature_matrix(data)[-1:]
    raw = float(predict_forest(artifact, matrix)[0])
    envelope = float(manifest["training_envelope"])
    served, clipped = clip_prediction(raw, envelope)
    metadata = ForecastServingMetadata(
        serving_mode="INTERNAL_ENABLED",
        model_id=MODEL_ID,
        model_status=STATUS,
        serving_status=STATUS,
        requested_model="v8",
        model_generation="v8",
        model_family="RandomForest",
        model_scope="POINT_FORECAST_ONLY",
        horizon=10,
        target_semantics="PI_LOG_RETURN",
        training_cutoff=CUTOFF,
        artifact_fingerprint=manifest["artifact_sha256"],
        feature_fingerprint=FEATURE_FINGERPRINT,
        archived_context=True,
        point_reproduction_status="REPRODUCED",
        probabilistic_reproduction_status="NOT_REPRODUCED",
        probabilistic_serving=False,
        benchmark_status="RETROSPECTIVE_LOCKBOX_NOT_PRISTINE",
        internal_only=True,
        rights_status="USAGE_RIGHTS_UNRESOLVED",
        raw_prediction=raw,
        served_prediction=served,
        prediction_clipped=clipped,
        training_envelope=envelope,
        warnings=(*WARNINGS, *(("V8_POINT_PREDICTION_CLIPPED",) if clipped else ())),
    )
    signal = InternalMarketRegimeSignal(
        model_id=MODEL_ID,
        as_of=origin,
        training_cutoff=CUTOFF,
        predicted_log_return=served,
        bounded_index_change_fraction=bounded_h10_change(served),
        input_evidence="ARCHIVED_EXTENDED_HISTORY_RIGHTS_UNRESOLVED_NOT_CURRENT_MARKET",
        input_sha256=manifest["archived_window_sha256"],
        dataset_doi=None,
        serving=metadata,
    )
    return ServingSelection(metadata=metadata, signal=signal)
