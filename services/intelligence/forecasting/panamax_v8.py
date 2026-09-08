"""PI-only v8 features and non-executable forest storage; no benchmark or quantiles.

CI remains signed in raw data. Invalid logarithms and extreme CI-derived cells
become unavailable, never a positive floor. The v6.4 implementation is untouched.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
from datetime import date
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray

from forecasting.panamax_v64 import FEATURES as FEATURES
from forecasting.panamax_v64 import SOURCES as SOURCES
from forecasting.seacharter_candidate import (
    LAGS,
    VOLATILITY_WINDOWS,
    BdiDataset,
    _difference,
    _rolling_sample_std,
)

MODEL_ID: Final = "PANAMAX_PI_H10_V8_EXTENDED_POINT"
STATUS: Final = "INTERNAL_V8_EXTENDED_HISTORY_POINT"
CUTOFF = date(2025, 3, 20)
HORIZON = EMBARGO = 10
CI_THRESHOLD = 2.0
PIPELINE_VERSION = "V8_28_FEATURES_CI_QUARANTINE_SHARED_TARGET_MASK_V1"
DATA_SHA = "635d4d59355e3829c3c43942d7a89994a00ce80474e859968348ba0b08472c2b"
PACKAGE_SHA = "6f413c7fda170e2a9b191e75da798a3d11416ffe3327d06b65947f7d0b4a92f0"
SOURCE_SHA = "6f496ff9529dc6cd3c515d3af080d83a1d1407459e15d9972e0ce3974acef147"
RF_PARAMETERS = {
    "n_estimators": 180,
    "min_samples_leaf": 5,
    "max_features": 0.8,
    "random_state": 42,
    "n_jobs": 2,
}


def validate_history(data: BdiDataset) -> None:
    if (
        not data.dates
        or tuple(sorted(set(data.dates))) != data.dates
        or data.dates[-1] > CUTOFF
        or set(data.values) != set(SOURCES)
    ):
        raise ValueError("v8 requires unique chronological archived four-index observations.")
    for name in SOURCES:
        values = data.values[name]
        if values.shape != (len(data.dates),) or not np.isfinite(values).all():
            raise ValueError("v8 raw observations must be aligned and finite.")
        if name != "CI" and (values <= 0).any():
            raise ValueError("Only CI may have non-positive observations.")


def read_history(payload: bytes) -> BdiDataset:
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
    if reader.fieldnames != ["Date", *SOURCES]:
        raise ValueError("v8 source schema must be exactly Date,HSI,SI,PI,CI.")
    rows = list(reader)
    data = BdiDataset(
        tuple(date.fromisoformat(r["Date"]) for r in rows),
        {n: np.array([float(r[n]) for r in rows], dtype=np.float64) for n in SOURCES},
        hashlib.sha256(payload).hexdigest(),
    )
    validate_history(data)
    return data


def feature_matrix(data: BdiDataset) -> NDArray[np.float64]:
    """Runtime equivalent of audited features; training uses exact pandas rolling std."""
    validate_history(data)
    with np.errstate(divide="ignore", invalid="ignore"):
        logs = {n: np.log(data.values[n]) for n in SOURCES}
        columns = [_difference(logs[n], lag) for n in SOURCES for lag in LAGS]
        daily = _difference(logs["PI"], 1)
        columns.extend(_rolling_sample_std(daily, w) for w in VOLATILITY_WINDOWS)
        columns.extend(logs["PI"] - logs[n] for n in ("HSI", "SI", "CI"))
    angle = 2 * np.pi * np.array([d.timetuple().tm_yday for d in data.dates]) / 365.25
    columns.extend((np.sin(angle), np.cos(angle)))
    matrix = np.column_stack(columns).astype(np.float64)
    for index, name in enumerate(FEATURES):
        if name.startswith("CI_r") or name == "PI_CI":
            matrix[np.abs(matrix[:, index]) > CI_THRESHOLD, index] = np.nan
    matrix[~np.isfinite(matrix)] = np.nan
    return matrix


def export_forest(model: Any) -> bytes:
    """Export only numeric tree arrays from TideForge's newly fitted PI estimator."""
    arrays: dict[str, Any] = {}
    for index, estimator in enumerate(model.estimators_):
        tree = estimator.tree_
        for name in ("children_left", "children_right", "feature", "threshold"):
            arrays[f"{index}_{name}"] = getattr(tree, name)
        arrays[f"{index}_value"] = tree.value[:, 0, 0]
    output = io.BytesIO()
    np.savez_compressed(output, **arrays)
    return output.getvalue()


def predict_forest(payload: bytes, matrix: NDArray[np.float64]) -> NDArray[np.float64]:
    """Read numeric NPZ only (pickle disabled), matching sklearn's float32 input."""
    if matrix.ndim != 2 or matrix.shape[1] != 28 or not np.isfinite(matrix).all():
        raise ValueError("v8 prediction requires exactly 28 finite ordered features.")
    names = ("children_left", "children_right", "feature", "threshold", "value")
    expected = {f"{i}_{n}" for i in range(180) for n in names}
    result = np.zeros(len(matrix), dtype=np.float64)
    inputs = matrix.astype(np.float32)
    with np.load(io.BytesIO(payload), allow_pickle=False) as forest:
        if set(forest.files) != expected:
            raise ValueError("PI-only forest must contain exactly 180 numeric trees.")
        for index in range(180):
            left, right, feature, threshold, value = (forest[f"{index}_{n}"] for n in names)
            count = len(left)
            if not 1 <= count <= 10000 or any(
                a.shape != (count,) or not np.isfinite(a).all()
                for a in (left, right, feature, threshold, value)
            ):
                raise ValueError("Invalid finite tree arrays.")
            if any(a.dtype.kind != "i" for a in (left, right, feature)):
                raise ValueError("Tree indices must be integers.")
            leaf = left == -1
            branch = ~leaf
            positions = np.arange(count)
            if (
                not np.array_equal(leaf, right == -1)
                or (feature[branch] < 0).any()
                or (feature[branch] >= 28).any()
                or any(
                    (a[branch] <= positions[branch]).any() or (a[branch] >= count).any()
                    for a in (left, right)
                )
            ):
                raise ValueError("Invalid or cyclic forest structure.")
            nodes = np.zeros(len(matrix), dtype=np.int64)
            active = ~leaf[nodes]
            while active.any():
                rows = np.flatnonzero(active)
                current = nodes[rows]
                goes_left = inputs[rows, feature[current]] <= threshold[current]
                nodes[rows] = np.where(goes_left, left[current], right[current])
                active = ~leaf[nodes]
            result += value[nodes]
    return result / 180


def clip_prediction(raw: float, envelope: float) -> tuple[float, bool]:
    if not math.isfinite(raw) or not math.isfinite(envelope) or envelope <= 0:
        raise ValueError("Prediction and positive training envelope must be finite.")
    served = max(-envelope, min(envelope, raw))
    return served, served != raw
