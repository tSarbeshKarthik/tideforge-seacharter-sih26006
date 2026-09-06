"""Audited, non-serving SeaCharter v6.3 Panamax research candidate.

The supplied package is treated as an untrusted ZIP. Pickle/joblib members are
checksummed but never deserialized. Evaluation always rebuilds the four-model
ensemble from the checksum-verified CSV using the corrected feature contract.
"""

from __future__ import annotations

import ast
import csv
import hashlib
import math
from dataclasses import dataclass
from datetime import date, datetime
from io import StringIO
from pathlib import Path, PurePosixPath
from statistics import fmean
from typing import Any, cast
from zipfile import BadZipFile, ZipFile, is_zipfile

import numpy as np
from numpy.typing import NDArray
from sklearn import __version__ as sklearn_version  # type: ignore[import-untyped]
from sklearn.ensemble import (  # type: ignore[import-untyped]
    ExtraTreesRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import Ridge  # type: ignore[import-untyped]
from sklearn.metrics import mean_absolute_error, mean_squared_error  # type: ignore[import-untyped]
from sklearn.pipeline import make_pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import StandardScaler  # type: ignore[import-untyped]

CANDIDATE_ID = "PANAMAX_PI_H10_V6_3_EXPERIMENTAL"
PACKAGE_CLASSIFICATION = "UNTRUSTED_EXTERNAL_ZIP"
EVALUATION_CLASS = "RETROSPECTIVE_RESEARCH_ESTIMATE"
EVIDENCE_STATUS = "NOT_FRESH_PROMOTION_EVIDENCE"
PROMOTION_STATUS = "PROMOTION_PENDING_FRESH_EVIDENCE"
EXPECTED_BDI_SHA256 = "38f43ae99bbf7e3b65af7ee5470905a5868ddd3752c143fc97087bf82a6d55f9"
EXPECTED_CMO_SHA256 = "9fdcfa8a2aed9a1bb545a10c1a5ce036c6a0acd4766f450424ca800b4b5a0225"
HORIZON_SESSIONS = 10
EMBARGO_SESSIONS = 10
RANDOM_STATE = 42
MODEL_NAMES = ("Ridge", "RandomForest", "ExtraTrees", "HistGradientBoosting")
VESSEL_COLUMNS = ("HSI", "SI", "PI", "CI")
RAW_COLUMNS = ("Date", "HSI", "SI", "PI", "CI", "DTI", "CTI")
PROHIBITED_RAW_FEATURES = frozenset(RAW_COLUMNS)
LAGS = (1, 5, 10, 20, 60)
VOLATILITY_WINDOWS = (10, 20, 60)
V62_EXPECTED_PI = {
    "mae": 0.14033859740131138,
    "rmse": 0.1957892300371431,
    "directional_accuracy": 0.5842696629213483,
    "zero_return_mae": 0.1523554710418125,
    "p10_p90_coverage": 0.6741573033707865,
    "mean_interval_width": 0.30460934025914993,
}


class CandidateAuditError(ValueError):
    """The external package or candidate construction violates the audit contract."""


@dataclass(frozen=True)
class PackageMember:
    path: str
    size_bytes: int
    sha256: str
    untrusted_serialized_artifact: bool


@dataclass(frozen=True)
class PackageAudit:
    container_size_bytes: int
    container_sha256: str
    members: tuple[PackageMember, ...]


@dataclass(frozen=True)
class BdiDataset:
    dates: tuple[date, ...]
    values: dict[str, NDArray[np.float64]]
    source_sha256: str


@dataclass(frozen=True)
class FeatureDataset:
    feature_names: tuple[str, ...]
    features: NDArray[np.float64]
    targets: NDArray[np.float64]
    origin_dates: tuple[date, ...]
    target_dates: tuple[date, ...]
    source_positions: NDArray[np.int64]
    feature_complete_observations: int
    target_complete_observations: int


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _safe_member_name(name: str) -> bool:
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts and not name.startswith(("/", "\\"))


def audit_zip_package(path: Path) -> PackageAudit:
    """Inspect and hash a ZIP without extracting or deserializing any member."""
    if not path.is_file() or not is_zipfile(path):
        raise CandidateAuditError("SeaCharter candidate must be a readable ZIP container.")
    container_payload = path.read_bytes()
    members: list[PackageMember] = []
    try:
        with ZipFile(path) as archive:
            for info in archive.infolist():
                if not _safe_member_name(info.filename):
                    raise CandidateAuditError("ZIP contains an unsafe member path.")
                if info.is_dir():
                    continue
                digest = hashlib.sha256()
                with archive.open(info) as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                suffix = PurePosixPath(info.filename).suffix.casefold()
                members.append(
                    PackageMember(
                        path=info.filename,
                        size_bytes=info.file_size,
                        sha256=digest.hexdigest(),
                        untrusted_serialized_artifact=suffix in {".joblib", ".pkl", ".pickle"},
                    )
                )
    except BadZipFile as exc:
        raise CandidateAuditError("SeaCharter candidate ZIP is corrupt.") from exc
    return PackageAudit(
        container_size_bytes=len(container_payload),
        container_sha256=_sha256(container_payload),
        members=tuple(members),
    )


def read_zip_member(path: Path, member: str) -> bytes:
    """Read a declared non-serialized member without extracting the archive."""
    if PurePosixPath(member).suffix.casefold() in {".joblib", ".pkl", ".pickle"}:
        raise CandidateAuditError("Serialized external artifacts may not be loaded.")
    if not _safe_member_name(member):
        raise CandidateAuditError("Unsafe ZIP member path.")
    try:
        with ZipFile(path) as archive:
            return archive.read(member)
    except (BadZipFile, KeyError) as exc:
        raise CandidateAuditError(f"Required ZIP member is unavailable: {member}") from exc


def _assignment(function: ast.FunctionDef, name: str) -> ast.AST:
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return node.value
    raise CandidateAuditError(f"Supplied source has no {name!r} assignment.")


def audit_v62_cti_bug(source: str, raw_columns: tuple[str, ...]) -> dict[str, object]:
    """Statically establish the raw-CTI fall-through without executing supplied code."""
    try:
        module = ast.parse(source)
    except SyntaxError as exc:
        raise CandidateAuditError("Supplied Python source cannot be parsed safely.") from exc
    vessel_values: tuple[str, ...] | None = None
    function: ast.FunctionDef | None = None
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "VESSELS" for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, tuple) and all(isinstance(item, str) for item in value):
                vessel_values = value
        if isinstance(node, ast.FunctionDef) and node.name == "build_features":
            function = node
    if vessel_values is None or function is None:
        raise CandidateAuditError("Supplied source lacks the expected v6.2 feature structure.")
    cols_node = _assignment(function, "cols")
    if not isinstance(cols_node, ast.List):
        raise CandidateAuditError("Supplied v6.2 cols declaration changed.")
    columns: list[str] = []
    for item in cols_node.elts:
        if isinstance(item, ast.Starred) and isinstance(item.value, ast.Name):
            if item.value.id != "VESSELS":
                raise CandidateAuditError("Unexpected starred v6.2 feature column source.")
            columns.extend(vessel_values)
        elif isinstance(item, ast.Constant) and isinstance(item.value, str):
            columns.append(item.value)
    excluded_node = _assignment(function, "excluded")
    excluded_literals = {
        node.value
        for node in ast.walk(excluded_node)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    automatic_feature_rule = any(
        isinstance(node, ast.ListComp)
        and any(
            isinstance(target, ast.Name) and target.id == "feats" for target in assign.targets
        )
        for assign in ast.walk(function)
        if isinstance(assign, ast.Assign)
        for node in (assign.value,)
    )
    cti_in_cols = "CTI" in columns
    cti_explicitly_excluded = "CTI" in excluded_literals or cti_in_cols
    bug_confirmed = (
        "CTI" in raw_columns and not cti_explicitly_excluded and automatic_feature_rule
    )
    return {
        "bug_confirmed": bug_confirmed,
        "cti_in_declared_cols": cti_in_cols,
        "cti_explicitly_excluded": cti_explicitly_excluded,
        "automatic_dataframe_feature_rule": automatic_feature_rule,
        "finding": (
            "Raw CTI remains in dataframe x and is selected by the automatic feature list."
            if bug_confirmed
            else "The expected accidental CTI fall-through was not established."
        ),
    }


def _parse_date(value: str) -> date:
    for pattern in ("%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), pattern).date()
        except ValueError:
            continue
    raise CandidateAuditError(f"Unsupported BDI date: {value!r}")


def load_bdi_csv(payload: bytes) -> BdiDataset:
    """Load the audited seven-column research CSV with no missing-value fabrication."""
    reader = csv.DictReader(StringIO(payload.decode("utf-8-sig")))
    if tuple(reader.fieldnames or ()) != RAW_COLUMNS:
        raise CandidateAuditError("BDI schema must be Date, HSI, SI, PI, CI, DTI, CTI.")
    parsed: list[tuple[date, dict[str, float]]] = []
    for row in reader:
        values: dict[str, float] = {}
        for column in RAW_COLUMNS[1:]:
            raw = row[column].strip()
            value = float(raw) if raw else math.nan
            if math.isfinite(value) and value <= 0:
                raise CandidateAuditError("BDI index observations must be positive.")
            values[column] = value
        parsed.append((_parse_date(row["Date"]), values))
    parsed.sort(key=lambda item: item[0])
    dates = tuple(item[0] for item in parsed)
    if len(dates) != len(set(dates)) or not dates:
        raise CandidateAuditError("BDI dates must be non-empty and unique.")
    arrays = {
        column: np.asarray([item[1][column] for item in parsed], dtype=np.float64)
        for column in RAW_COLUMNS[1:]
    }
    required = (*VESSEL_COLUMNS, "DTI")
    if any(not np.isfinite(arrays[column]).all() for column in required):
        raise CandidateAuditError("Required BDI/DTI series contain missing values.")
    return BdiDataset(dates=dates, values=arrays, source_sha256=_sha256(payload))


def _difference(values: NDArray[np.float64], lag: int) -> NDArray[np.float64]:
    result = np.full(values.size, np.nan, dtype=np.float64)
    result[lag:] = values[lag:] - values[:-lag]
    return result


def _rolling_sample_std(values: NDArray[np.float64], window: int) -> NDArray[np.float64]:
    result = np.full(values.size, np.nan, dtype=np.float64)
    for index in range(window - 1, values.size):
        sample = values[index - window + 1 : index + 1]
        if np.isfinite(sample).all():
            result[index] = float(np.std(sample, ddof=1))
    return result


def build_pi_h10_features(
    data: BdiDataset, *, reproduce_v62_bug: bool = False
) -> FeatureDataset:
    """Build H10 features; corrected mode can never admit any raw index level."""
    logs = {
        column: np.log(data.values[column]) for column in (*VESSEL_COLUMNS, "DTI")
    }
    engineered: list[tuple[str, NDArray[np.float64]]] = []
    for column in (*VESSEL_COLUMNS, "DTI"):
        for lag in LAGS:
            engineered.append((f"{column}_r{lag}", _difference(logs[column], lag)))
    pi_daily_return = _difference(logs["PI"], 1)
    for window in VOLATILITY_WINDOWS:
        engineered.append(
            (f"PI_vol{window}", _rolling_sample_std(pi_daily_return, window))
        )
    for column in ("HSI", "SI", "CI"):
        engineered.append((f"PI_{column}", logs["PI"] - logs[column]))
    day_of_year = np.asarray(
        [item.timetuple().tm_yday for item in data.dates], dtype=np.float64
    )
    engineered.extend(
        (
            ("sin_doy", np.sin(2 * np.pi * day_of_year / 365.25)),
            ("cos_doy", np.cos(2 * np.pi * day_of_year / 365.25)),
        )
    )
    if reproduce_v62_bug:
        named_values = [("CTI", data.values["CTI"]), *engineered]
    else:
        named_values = engineered
        if any(name in PROHIBITED_RAW_FEATURES for name, _ in named_values):
            raise CandidateAuditError("A prohibited raw index entered the corrected feature set.")
    feature_names = tuple(name for name, _ in named_values)
    if not reproduce_v62_bug and "CTI" in feature_names:
        raise CandidateAuditError("CTI is forbidden in the corrected candidate.")
    matrix = np.column_stack([values for _, values in named_values]).astype(np.float64)
    target = np.full(len(data.dates), np.nan, dtype=np.float64)
    target[:-HORIZON_SESSIONS] = (
        logs["PI"][HORIZON_SESSIONS:] - logs["PI"][:-HORIZON_SESSIONS]
    )
    target_dates: list[date | None] = [None] * len(data.dates)
    for index in range(len(data.dates) - HORIZON_SESSIONS):
        target_dates[index] = data.dates[index + HORIZON_SESSIONS]
    feature_mask = np.isfinite(matrix).all(axis=1)
    target_mask = feature_mask & np.isfinite(target)
    positions = np.flatnonzero(target_mask).astype(np.int64)
    resolved_target_dates: list[date] = []
    for position in positions:
        target_date = target_dates[int(position)]
        if target_date is None:
            raise CandidateAuditError("A complete H10 target has no target date.")
        resolved_target_dates.append(target_date)
    return FeatureDataset(
        feature_names=feature_names,
        features=matrix[target_mask],
        targets=target[target_mask],
        origin_dates=tuple(data.dates[index] for index in positions),
        target_dates=tuple(resolved_target_dates),
        source_positions=positions,
        feature_complete_observations=int(feature_mask.sum()),
        target_complete_observations=int(target_mask.sum()),
    )


def _models() -> dict[str, Any]:
    return {
        "Ridge": make_pipeline(StandardScaler(), Ridge(alpha=10)),
        "RandomForest": RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=5,
            max_features=0.8,
            random_state=RANDOM_STATE,
            n_jobs=1,
        ),
        "ExtraTrees": ExtraTreesRegressor(
            n_estimators=300,
            min_samples_leaf=4,
            max_features=0.8,
            random_state=RANDOM_STATE,
            n_jobs=1,
        ),
        "HistGradientBoosting": HistGradientBoostingRegressor(
            learning_rate=0.04,
            max_leaf_nodes=12,
            l2_regularization=2,
            random_state=RANDOM_STATE,
        ),
    }


def _metrics(actual: NDArray[np.float64], predicted: NDArray[np.float64]) -> dict[str, float]:
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(mean_squared_error(actual, predicted) ** 0.5),
        "directional_accuracy": float(np.mean((predicted >= 0) == (actual >= 0))),
    }


def _inner_weights(
    train_features: NDArray[np.float64],
    train_targets: NDArray[np.float64],
    validation_features: NDArray[np.float64],
    validation_targets: NDArray[np.float64],
) -> dict[str, float]:
    errors: dict[str, float] = {}
    for name, model in _models().items():
        model.fit(train_features, train_targets)
        errors[name] = float(
            mean_absolute_error(validation_targets, model.predict(validation_features))
        )
    inverse = {name: 1.0 / (error + 1e-6) for name, error in errors.items()}
    total = sum(inverse.values())
    return {name: value / total for name, value in inverse.items()}


def _ensemble_predict(
    fitted: dict[str, Any], weights: dict[str, float], features: NDArray[np.float64]
) -> NDArray[np.float64]:
    prediction = np.zeros(features.shape[0], dtype=np.float64)
    for name, weight in weights.items():
        prediction += weight * np.asarray(fitted[name].predict(features), dtype=np.float64)
    return prediction


def _nested_score(
    data: FeatureDataset,
    development_end: int,
    *,
    fold_count: int = 4,
    outer_size: int = 60,
    inner_size: int = 40,
) -> tuple[list[dict[str, object]], NDArray[np.float64], dict[str, float]]:
    first_end = development_end - fold_count * (outer_size + EMBARGO_SESSIONS)
    if first_end < inner_size + EMBARGO_SESSIONS + 150:
        raise CandidateAuditError("Insufficient history for the frozen nested evaluation.")
    records: list[dict[str, object]] = []
    residuals: list[float] = []
    fold_weights: list[dict[str, float]] = []
    for fold in range(fold_count):
        train_end = first_end + fold * (outer_size + EMBARGO_SESSIONS)
        validation_start = train_end + EMBARGO_SESSIONS
        inner_train_end = train_end - inner_size - EMBARGO_SESSIONS
        inner_validation_start = inner_train_end + EMBARGO_SESSIONS
        weights = _inner_weights(
            data.features[:inner_train_end],
            data.targets[:inner_train_end],
            data.features[inner_validation_start:train_end],
            data.targets[inner_validation_start:train_end],
        )
        fitted = {
            name: model.fit(data.features[:train_end], data.targets[:train_end])
            for name, model in _models().items()
        }
        stop = validation_start + outer_size
        predicted = _ensemble_predict(
            fitted, weights, data.features[validation_start:stop]
        )
        actual = data.targets[validation_start:stop]
        residuals.extend(np.abs(actual - predicted).tolist())
        records.append(
            {
                "fold": fold + 1,
                "train_start": data.origin_dates[0].isoformat(),
                "train_end": data.origin_dates[train_end - 1].isoformat(),
                "validation_start": data.origin_dates[validation_start].isoformat(),
                "validation_end": data.origin_dates[stop - 1].isoformat(),
                "embargo_published_sessions": EMBARGO_SESSIONS,
                "observations": outer_size,
                "weights": weights,
                **_metrics(actual, predicted),
            }
        )
        fold_weights.append(weights)
    average_weights = {
        name: fmean(weights[name] for weights in fold_weights) for name in MODEL_NAMES
    }
    weight_total = sum(average_weights.values())
    normalized = {name: value / weight_total for name, value in average_weights.items()}
    return records, np.asarray(residuals, dtype=np.float64), normalized


def _conformal_quantile(residuals: NDArray[np.float64], alpha: float = 0.2) -> float:
    count = residuals.size
    if count == 0:
        raise CandidateAuditError("Conformal calibration residuals are empty.")
    level = min(1.0, math.ceil((count + 1) * (1 - alpha)) / count)
    return float(np.quantile(residuals, level, method="higher"))


def _point_in_time_baselines(
    raw: BdiDataset, data: FeatureDataset, assessment_start: int
) -> dict[str, dict[str, float]]:
    actual = data.targets[assessment_start:]
    pi_logs = np.log(raw.values["PI"])
    one_session = _difference(pi_logs, 1)
    historical: list[float] = []
    momentum: list[float] = []
    for position in data.source_positions[assessment_start:]:
        available = one_session[1 : int(position) + 1]
        historical.append(float(np.mean(available)) * HORIZON_SESSIONS)
        momentum.append(float(np.mean(available[-5:])) * HORIZON_SESSIONS)
    zero = np.zeros(actual.size, dtype=np.float64)
    return {
        "zero_return": _metrics(actual, zero),
        "persistence_equivalent": _metrics(actual, zero),
        "historical_mean_return": _metrics(
            actual, np.asarray(historical, dtype=np.float64)
        ),
        "momentum_return": _metrics(actual, np.asarray(momentum, dtype=np.float64)),
    }


def evaluate_pi_candidate(raw: BdiDataset, *, reproduce_v62_bug: bool) -> dict[str, Any]:
    """Run the frozen architecture on a retrospective historical assessment segment."""
    data = build_pi_h10_features(raw, reproduce_v62_bug=reproduce_v62_bug)
    assessment_count = int(data.target_complete_observations * 0.2)
    development_end = data.target_complete_observations - assessment_count - EMBARGO_SESSIONS
    folds, residuals, weights = _nested_score(data, development_end)
    fitted = {
        name: model.fit(data.features[:development_end], data.targets[:development_end])
        for name, model in _models().items()
    }
    assessment_start = data.target_complete_observations - assessment_count
    actual = data.targets[assessment_start:]
    predicted = _ensemble_predict(fitted, weights, data.features[assessment_start:])
    radius = _conformal_quantile(residuals)
    lower = predicted - radius
    upper = predicted + radius
    aggregate = {
        metric: fmean(cast(float, fold[metric]) for fold in folds)
        for metric in ("mae", "rmse", "directional_accuracy")
    }
    worst = {
        "mae": max(cast(float, fold["mae"]) for fold in folds),
        "rmse": max(cast(float, fold["rmse"]) for fold in folds),
        "directional_accuracy": min(
            cast(float, fold["directional_accuracy"]) for fold in folds
        ),
    }
    baselines = _point_in_time_baselines(raw, data, assessment_start)
    model_metrics = _metrics(actual, predicted)
    zero_mae = baselines["zero_return"]["mae"]
    return {
        "feature_schema": list(data.feature_names),
        "feature_count": len(data.feature_names),
        "feature_complete_observations": data.feature_complete_observations,
        "target_complete_observations": data.target_complete_observations,
        "first_origin_date": data.origin_dates[0].isoformat(),
        "last_origin_date": data.origin_dates[-1].isoformat(),
        "development_observations": development_end,
        "assessment_observations": assessment_count,
        "assessment_start": data.origin_dates[assessment_start].isoformat(),
        "assessment_end": data.origin_dates[-1].isoformat(),
        "folds": folds,
        "fold_aggregate": aggregate,
        "worst_fold": worst,
        "ensemble_weights": weights,
        "model_metrics": model_metrics,
        "baselines": baselines,
        "relative_mae_improvement_vs_zero_return": (
            zero_mae - model_metrics["mae"]
        )
        / zero_mae,
        "probabilistic": {
            "method": "SPLIT_CONFORMAL_SYMMETRIC_P10_P90",
            "nominal_coverage": 0.8,
            "measured_coverage": float(np.mean((actual >= lower) & (actual <= upper))),
            "mean_interval_width_log_return": float(np.mean(upper - lower)),
            "calibration_residual_observations": int(residuals.size),
            "distribution_shift_warning": (
                "Coverage is a retrospective measurement, not an 80% calibration claim; "
                "non-stationary market regimes can violate exchangeability."
            ),
        },
    }


def run_candidate_audit(package_path: Path) -> dict[str, Any]:
    """Audit v6.2 and rebuild both defective and corrected PI evaluations."""
    package = audit_zip_package(package_path)
    root = "SeaCharterAI_v6_package/"
    member_map = {item.path: item for item in package.members}
    required = {
        f"{root}SeaCharterAI_v6_FINAL.ipynb",
        f"{root}seacharter_v6.py",
        f"{root}BDI_data.csv",
        f"{root}CMO-Historical-Data-Monthly.xlsx",
        f"{root}v6_artifacts/final_test_metrics.csv",
        f"{root}SeaCharterAI_v6_README.md",
        f"{root}README_FIRST.txt",
    }
    if not required.issubset(member_map):
        raise CandidateAuditError("SeaCharter package is missing required audit members.")
    bdi_payload = read_zip_member(package_path, f"{root}BDI_data.csv")
    cmo_payload = read_zip_member(package_path, f"{root}CMO-Historical-Data-Monthly.xlsx")
    if _sha256(bdi_payload) != EXPECTED_BDI_SHA256:
        raise CandidateAuditError("Package BDI data does not match the validated Mendeley CSV.")
    if _sha256(cmo_payload) != EXPECTED_CMO_SHA256:
        raise CandidateAuditError("Package CMO workbook does not match the approved workbook.")
    raw = load_bdi_csv(bdi_payload)
    source = read_zip_member(package_path, f"{root}seacharter_v6.py").decode(
        "utf-8", errors="strict"
    )
    bug = audit_v62_cti_bug(source, RAW_COLUMNS)
    if bug["bug_confirmed"] is not True:
        raise CandidateAuditError("The reported v6.2 CTI bug was not independently confirmed.")
    reproduction = evaluate_pi_candidate(raw, reproduce_v62_bug=True)
    supplied_comparison: dict[str, dict[str, float]] = {
        metric: {
            "expected": expected,
            "recomputed": (
                float(reproduction["baselines"]["zero_return"]["mae"])
                if metric == "zero_return_mae"
                else float(reproduction["probabilistic"]["measured_coverage"])
                if metric == "p10_p90_coverage"
                else float(reproduction["probabilistic"]["mean_interval_width_log_return"])
                if metric == "mean_interval_width"
                else float(reproduction["model_metrics"][metric])
            ),
        }
        for metric, expected in V62_EXPECTED_PI.items()
    }
    for comparison in supplied_comparison.values():
        comparison["absolute_difference"] = abs(
            float(comparison["expected"]) - float(comparison["recomputed"])
        )
    material_difference = any(
        comparison["absolute_difference"] > (0.002 if metric in {"mae", "rmse"} else 0.005)
        for metric, comparison in supplied_comparison.items()
    )
    corrected = evaluate_pi_candidate(raw, reproduce_v62_bug=False)
    return {
        "schema_version": "1.0",
        "candidate_id": CANDIDATE_ID,
        "package_classification": PACKAGE_CLASSIFICATION,
        "package": {
            "filename": package_path.name,
            "size_bytes": package.container_size_bytes,
            "sha256": package.container_sha256,
            "zip_verified": True,
            "members": [item.__dict__ for item in package.members],
            "serialized_artifact_policy": (
                "Supplied pickle/joblib members were hashed as opaque bytes and never deserialized."
            ),
        },
        "dataset": {
            "dataset_id": "MENDELEY-T76CKH2YGG-V1-PI",
            "dataset_version": "mendeley-v1+received-38f43ae99bbf",
            "doi": "10.17632/t76ckh2ygg.1",
            "licence": "CC-BY-4.0",
            "bdi_sha256": raw.source_sha256,
            "cmo_sha256": _sha256(cmo_payload),
            "raw_pi_observations": int(np.isfinite(raw.values["PI"]).sum()),
            "cti_missing_observations": int(np.isnan(raw.values["CTI"]).sum()),
            "dti_semantics": "Baltic Dirty Tanker Index, index points",
            "dti_point_in_time_limit": (
                "Same-date published-session observation only; no intraday timestamp or revision "
                "history is available, so use remains retrospective research only."
            ),
        },
        "v6_2_source_audit": {
            **bug,
            "generated_feature_list": reproduction["feature_schema"],
        },
        "v6_2_reproduction": {
            "label": "V6_2_RETROSPECTIVE_REPRODUCTION",
            "environment_sklearn_version": sklearn_version,
            "materially_different_from_supplied_metrics": material_difference,
            "comparison": supplied_comparison,
            "result": reproduction,
            "reproducibility_limit": (
                "The package specifies scikit-learn>=1.4 rather than an exact version; small "
                "tree-ensemble numeric drift is therefore possible."
            ),
        },
        "v6_3_corrected": {
            "candidate_status": "EXPERIMENTAL_RESEARCH_CANDIDATE",
            "evaluation_class": EVALUATION_CLASS,
            "evidence_status": EVIDENCE_STATUS,
            "promotion_status": PROMOTION_STATUS,
            "promotion_eligible": False,
            "runtime_serving_enabled": False,
            "decision_engine_consumption_enabled": False,
            "target": "PI",
            "target_formulation": "FUTURE_LOG_RETURN",
            "horizon_published_sessions": HORIZON_SESSIONS,
            "embargo_published_sessions": EMBARGO_SESSIONS,
            "random_state": RANDOM_STATE,
            "models": list(MODEL_NAMES),
            "ensemble_method": "INVERSE_INNER_VALIDATION_MAE_WEIGHTED_MEAN",
            "cti_excluded": True,
            "cmo_enabled": False,
            "raw_target_index_levels_excluded": True,
            "dti_enabled": True,
            "result": corrected,
            "limitations": [
                "RETROSPECTIVE_RESEARCH_ESTIMATE",
                "NOT_FRESH_PROMOTION_EVIDENCE",
                "Architecture-level reuse of 2012-2019 historical holdouts prevents promotion.",
                "The open Mendeley copy is not a licensed Baltic Exchange production feed.",
                "PI is a market index in index points, not a route freight rate.",
                "CMO is disabled and CTI is explicitly excluded.",
            ],
        },
        "fresh_evidence_gate": {
            "status": PROMOTION_STATUS,
            "required": (
                "Provenance-approved observations never used for development, architecture or "
                "hyperparameter selection, or any previous final-test inspection."
            ),
            "preferred_data": "Post-2019 Panamax observations from a provenance-approved source.",
        },
    }
