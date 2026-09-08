"""One authorized full-history PI refit; never runs selection, backtests or calibration.

Run as a module from services/intelligence, with pandas 2.3.3 in an isolated
provisioning environment. Existing outputs are never overwritten. The runtime
requires no pandas and never loads any external executable model artifact.
"""

from __future__ import annotations

import hashlib
import io
import json
import platform
from importlib.metadata import version
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from sklearn.ensemble import RandomForestRegressor  # type: ignore[import-untyped]
from threadpoolctl import threadpool_limits  # type: ignore[import-untyped]

from forecasting.panamax_v8 import (
    CI_THRESHOLD,
    CUTOFF,
    DATA_SHA,
    EMBARGO,
    FEATURES,
    HORIZON,
    MODEL_ID,
    PACKAGE_SHA,
    PIPELINE_VERSION,
    RF_PARAMETERS,
    SOURCE_SHA,
    SOURCES,
    STATUS,
    export_forest,
    feature_matrix,
    predict_forest,
    read_history,
)
from forecasting.panamax_v64 import FEATURE_FINGERPRINT
from forecasting.seacharter_candidate import LAGS, VOLATILITY_WINDOWS, BdiDataset

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "data/incoming/internal_models/v8"
REGISTRY = ROOT / "data/reference/freight/internal_v8_point_registry.json"
DEPENDENCIES = {
    "python": "3.12.10",
    "numpy": "2.5.2",
    "pandas": "2.3.3",
    "scikit-learn": "1.9.0",
    "scipy": "1.18.1",
}


def audited_training_frame(payload: bytes) -> Any:
    # Optional OFFLINE provisioning dependency only. Never imported by runtime.
    import pandas as pd  # type: ignore[import-untyped]

    frame = pd.read_csv(io.BytesIO(payload))
    frame["Date"] = pd.to_datetime(frame["Date"])
    with np.errstate(divide="ignore", invalid="ignore"):
        logs = np.log(frame[list(SOURCES)])
        for name in SOURCES:
            for lag in LAGS:
                frame[f"{name}_r{lag}"] = logs[name].diff(lag)
        for window in VOLATILITY_WINDOWS:
            frame[f"PI_vol{window}"] = logs["PI"].diff().rolling(window).std()
        for name in ("HSI", "SI", "CI"):
            frame[f"PI_{name}"] = logs.PI - logs[name]
        angle = 2 * np.pi * frame.Date.dt.dayofyear / 365.25
        frame["sin_doy"], frame["cos_doy"] = np.sin(angle), np.cos(angle)
        # Preserve the audited shared complete-case filter. No non-PI estimator.
        for name in SOURCES:
            frame[f"y_{name}"] = np.log(frame[name].shift(-HORIZON) / frame[name])
    quarantined = 0
    for name in (*[f"CI_r{lag}" for lag in LAGS], "PI_CI", "y_CI"):
        mask = frame[name].abs() > CI_THRESHOLD
        quarantined += int(mask.sum())
        frame.loc[mask, name] = np.nan
    frame.attrs["extreme_value_cells_quarantined"] = quarantined
    return frame


def provision() -> None:
    if OUTPUT.exists() or REGISTRY.exists():
        raise FileExistsError("v8 provisioning is one-shot; existing outputs cannot be replaced.")
    for name, expected in DEPENDENCIES.items():
        actual = platform.python_version() if name == "python" else version(name)
        if actual != expected:
            raise ValueError(f"Provisioning dependency mismatch: {name}.")
    package = (ROOT / "data/incoming/friends/SeaCharterAI_v8_PRODUCTION_READY.zip").read_bytes()
    if hashlib.sha256(package).hexdigest() != PACKAGE_SHA:
        raise ValueError("Unapproved package checksum.")
    with ZipFile(io.BytesIO(package)) as archive:
        prefix = "SeaCharterAI_freeze_release/"
        source = archive.read(prefix + "seacharter_v8_extended.py")
        payload = archive.read(prefix + "data/Baltic_Dry_Indices_2012_2025.csv")
        # Only these named members are read; source is hashed, not executed.
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA:
        raise ValueError("Audited source checksum changed.")
    data = read_history(payload)
    if data.source_sha256 != DATA_SHA or data.dates[-1] != CUTOFF or len(data.dates) != 3146:
        raise ValueError("Unapproved extended-history observations.")
    frame = audited_training_frame(payload)
    required = [*FEATURES, *[f"y_{name}" for name in SOURCES]]
    fit = frame.dropna(subset=required)
    if len(fit) != 2884 or frame.attrs["extreme_value_cells_quarantined"] != 150:
        raise ValueError("Audited shared row filter or CI quarantine changed.")
    matrix = fit[list(FEATURES)].to_numpy(dtype=np.float64)
    targets = fit.y_PI.to_numpy(dtype=np.float64)
    native = feature_matrix(data)
    np.testing.assert_allclose(
        native,
        frame[list(FEATURES)].to_numpy(dtype=np.float64),
        rtol=0,
        atol=1e-12,
        equal_nan=True,
    )
    # The only fit in this script: fixed PI RF, CMO off, no preprocessing steps.
    with threadpool_limits(limits=1):
        model = RandomForestRegressor(**RF_PARAMETERS).fit(matrix, targets)
        expected = model.predict(matrix)
        latest = float(model.predict(frame[list(FEATURES)].tail(1).to_numpy())[0])
    artifact = export_forest(model)
    np.testing.assert_allclose(predict_forest(artifact, matrix), expected, rtol=0, atol=1e-14)
    np.testing.assert_allclose(
        predict_forest(artifact, native[fit.index]),
        expected,
        rtol=0,
        atol=1e-14,
    )
    window_data = BdiDataset(
        data.dates[-61:],
        {n: data.values[n][-61:] for n in SOURCES},
        DATA_SHA,
    )
    np.testing.assert_allclose(
        predict_forest(artifact, feature_matrix(window_data)[-1:]),
        [latest],
        rtol=0,
        atol=1e-14,
    )
    window = {
        "source_sha256": DATA_SHA,
        "rights_status": "USAGE_RIGHTS_UNRESOLVED",
        "rows": [
            {"Date": day.isoformat(), **{n: float(window_data.values[n][i]) for n in SOURCES}}
            for i, day in enumerate(window_data.dates)
        ],
    }
    window_bytes = (json.dumps(window, indent=2) + "\n").encode()
    manifest = {
        "model_id": MODEL_ID,
        "status": STATUS,
        "model_generation": "v8",
        "model_family": "RandomForest",
        "model_scope": "POINT_FORECAST_ONLY",
        "target_semantics": "PI_LOG_RETURN",
        "horizon": HORIZON,
        "embargo": EMBARGO,
        "random_seed": 42,
        "ordered_features": list(FEATURES),
        "feature_fingerprint": FEATURE_FINGERPRINT,
        "pipeline_version": PIPELINE_VERSION,
        "source_indices": list(SOURCES),
        "dti_excluded": True,
        "cti_excluded": True,
        "external_macro_disabled": True,
        "training_cutoff": CUTOFF.isoformat(),
        "last_training_origin": str(fit.Date.iloc[-1].date()),
        "source_start": data.dates[0].isoformat(),
        "source_rows": len(data.dates),
        "training_examples": len(fit),
        "training_envelope": float(np.max(np.abs(targets))),
        "hyperparameters": model.get_params(deep=False),
        "dependencies": DEPENDENCIES,
        "training_data_sha256": DATA_SHA,
        "package_sha256": PACKAGE_SHA,
        "audited_package_source_sha256": SOURCE_SHA,
        "artifact_format": "NUMERIC_TREE_NPZ_ALLOW_PICKLE_FALSE",
        "artifact_sha256": hashlib.sha256(artifact).hexdigest(),
        "archived_window_sha256": hashlib.sha256(window_bytes).hexdigest(),
        "artifact_origin": "TIDEFORGE_LOCAL_PI_ONLY_FULL_HISTORY_REFIT",
        "internal_only": True,
        "official_status": "BASELINE_WINNER",
        "rights_status": "USAGE_RIGHTS_UNRESOLVED",
        "archived_context": True,
        "point_forecast_reproduction": "REPRODUCED",
        "probabilistic_reproduction": "NOT_REPRODUCED",
        "probabilistic_serving": False,
        "benchmark_status": "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE",
        "reproduction_record": "docs/methodology/internal-ml-v8-extended.md",
        "ci_nonpositive_observations": 44,
        "ci_minimum": -372,
        "ci_extreme_threshold": CI_THRESHOLD,
        "ci_quarantined_cells": 150,
        "latest_gap_calendar_days": 14,
        "availability_basis": "ARCHIVED_END_OF_SESSION_ASSUMPTION_NOT_VERIFIED_PUBLICATION_TIME",
        "serialization_parity": "ALL_FIT_ROWS_AND_LATEST_WINDOW_WITHIN_1E-14",
        "runtime_feature_parity": "ALL_ROWS_WITHIN_1E-12_SAME_NAN_MASK",
        "benchmark_rerun": False,
        "implementation_sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in (
                "services/intelligence/forecasting/panamax_v8.py",
                "services/intelligence/forecasting/panamax_v64.py",
                "services/intelligence/forecasting/seacharter_candidate.py",
            )
        },
    }
    OUTPUT.mkdir(parents=True)
    (OUTPUT / "point_forest.npz").write_bytes(artifact)
    (OUTPUT / "archived_window.json").write_bytes(window_bytes)
    REGISTRY.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        json.dumps(
            {
                "manifest_sha256": hashlib.sha256(REGISTRY.read_bytes()).hexdigest(),
                "artifact_sha256": manifest["artifact_sha256"],
                "latest_raw_point": latest,
                "training_examples": len(fit),
            }
        )
    )


if __name__ == "__main__":
    provision()
