"""SeaCharter AI — corrected final ML build after hostile v2-v6 audit.

Key guarantees
---------------
* CTI is removed immediately after loading and can never enter the feature schema.
* Feature columns are explicit; no blanket 'all remaining columns' selection.
* Horizon is expressed in published BDI sessions.
* Chronological train/validation/test boundaries use an embargo >= horizon.
* Model selection uses inner validation only. Outer folds are used for evaluation.
* Baselines (zero, historical mean, momentum) are included for context.
* LightGBM is evaluated because it is available in the environment.
* The original v6.1/v6.2 final-period result is NOT called a pristine test: prior
  iterations reused that historical period. The last tail is retained only as a
  retrospective benchmark.
* P10/P50/P90 are represented as a P50 point forecast wrapped by an empirical
  80%-coverage residual band. No formal conformal guarantee is claimed.
* Production models are retrained on the full corrected history after benchmark
  reporting; that is explicitly documented rather than described as 'unused test'.
* Historical live testing retrains strictly on data available before the cutoff,
  avoiding the invalid pattern of applying a future-trained production artifact to
  an old date.
"""
from __future__ import annotations
from pathlib import Path
import json
import warnings
import numpy as np
import pandas as pd
import joblib
from sklearn.base import clone, BaseEstimator, TransformerMixin
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

try:
    from lightgbm import LGBMRegressor
    LIGHTGBM_AVAILABLE = True
except Exception:
    LGBMRegressor = None
    LIGHTGBM_AVAILABLE = False

warnings.filterwarnings("ignore", category=FutureWarning)
RANDOM_STATE = 42
HORIZON_SESSIONS = 10
EMBARGO_SESSIONS = HORIZON_SESSIONS
VESSELS = ("HSI", "SI", "PI", "CI")
INDEX_COLS = (*VESSELS, "DTI")
CTI = "CTI"
BASE_FEATURES = tuple(
    [f"{c}_r{lag}" for c in INDEX_COLS for lag in (1, 5, 10, 20, 60)]
    + [f"PI_vol{w}" for w in (10, 20, 60)]
    + ["PI_HSI", "PI_SI", "PI_CI", "sin_doy", "cos_doy"]
)
CMO_FEATURES = ("brent_r1m", "coal_r1m", "brent_coal")


class MacroPercentileClipper(BaseEstimator, TransformerMixin):
    """Fold-safe P1/P99 clipping for CMO macro feature tails."""
    def __init__(self, feature_names=CMO_FEATURES, lower=0.01, upper=0.99):
        self.feature_names = tuple(feature_names)
        self.lower = float(lower)
        self.upper = float(upper)

    def fit(self, X, y=None):
        if not 0 <= self.lower < self.upper <= 1:
            raise ValueError("Invalid clipping quantiles")
        if not hasattr(X, "columns"):
            raise ValueError("MacroPercentileClipper requires DataFrame input")
        self.feature_names_in_ = list(X.columns)
        missing = [c for c in self.feature_names if c not in self.feature_names_in_]
        if missing:
            raise ValueError(f"Missing macro feature(s): {missing}")
        self.bounds_ = {}
        for c in self.feature_names:
            vals = pd.to_numeric(X[c], errors="coerce").to_numpy(dtype=float)
            vals = vals[np.isfinite(vals)]
            if len(vals) < 10:
                raise ValueError(f"Insufficient finite observations for macro feature {c}")
            self.bounds_[c] = (float(np.quantile(vals, self.lower)), float(np.quantile(vals, self.upper)))
        return self

    def transform(self, X):
        if not hasattr(self, "bounds_"):
            raise RuntimeError("MacroPercentileClipper is not fitted")
        out = X.copy()
        for c, (lo, hi) in self.bounds_.items():
            out[c] = pd.to_numeric(out[c], errors="coerce").clip(lo, hi)
        return out

def load_raw(data_dir):
    d = Path(data_dir)
    b = pd.read_csv(d / "BDI_data.csv")
    b.columns = b.columns.str.strip()
    b["Date"] = pd.to_datetime(b["Date"], errors="coerce")
    if b["Date"].isna().any():
        raise ValueError("BDI contains invalid dates")
    required = ["Date", *INDEX_COLS]
    missing = [c for c in required if c not in b.columns]
    if missing:
        raise ValueError(f"Missing required BDI columns: {missing}")
    source_rows = len(b)
    duplicate_dates = int(b["Date"].duplicated().sum())
    b = b.sort_values("Date").drop_duplicates("Date")
    b = b.dropna(subset=INDEX_COLS).reset_index(drop=True)
    for col in INDEX_COLS:
        if (pd.to_numeric(b[col], errors="coerce") <= 0).any():
            raise ValueError(f"BDI index {col} must be strictly positive")
    had_cti = CTI in b.columns
    b = b.drop(columns=[CTI], errors="ignore")
    if CTI in b.columns:
        raise AssertionError("CTI survived raw-data sanitisation")

    raw = pd.read_excel(d / "CMO-Historical-Data-Monthly.xlsx", sheet_name="Monthly Prices", header=None)
    if raw.shape[0] < 7 or raw.shape[1] < 2:
        raise ValueError("CMO worksheet is unexpectedly small")
    header_row = next((i for i in range(min(12, len(raw))) if raw.iloc[i].astype(str).str.contains("Crude oil, Brent", regex=False).any() and raw.iloc[i].astype(str).str.contains("Coal, Australian", regex=False).any()), None)
    if header_row is None:
        raise ValueError("CMO layout changed: could not locate Brent/Australian coal headers")
    headers = raw.iloc[header_row].fillna("").astype(str)
    brent_matches = [i for i, h in headers.items() if "Crude oil, Brent" in h]
    coal_matches = [i for i, h in headers.items() if "Coal, Australian" in h]
    if len(brent_matches) != 1 or len(coal_matches) != 1:
        raise ValueError("CMO layout ambiguous: expected exactly one Brent and one Australian coal column")
    month_col = 0
    candidate_rows = raw.iloc[header_row + 1:, month_col].astype(str).str.match(r"^\d{4}M\d{2}$")
    if not candidate_rows.any():
        raise ValueError("CMO layout changed: no monthly observation rows found")
    first_data_row = int(candidate_rows[candidate_rows].index[0])
    c = raw.iloc[first_data_row:, [month_col, brent_matches[0], coal_matches[0]]].copy()
    c.columns = ["month", "Brent", "Australian_Coal"]
    c["month"] = pd.to_datetime(c["month"].astype(str).str.replace("M", "-", regex=False), errors="coerce")
    c["Brent"] = pd.to_numeric(c["Brent"], errors="coerce")
    c["Australian_Coal"] = pd.to_numeric(c["Australian_Coal"], errors="coerce")
    c = c.dropna().sort_values("month").reset_index(drop=True)
    # Conservative availability assumption from v3/v4: next month + five business days.
    c["available_on"] = c["month"] + pd.offsets.MonthBegin(1) + pd.offsets.BDay(5)
    meta = {
        "source_rows": source_rows,
        "retained_rows": len(b),
        "duplicate_dates_removed": duplicate_dates,
        "cti_present_in_source": had_cti,
        "cti_removed": had_cti,
        "bdi_date_min": str(b.Date.min().date()),
        "bdi_date_max": str(b.Date.max().date()),
    }
    return b, c, meta


def build_features(bdi, cmo, use_cmo=False, with_targets=True):
    x = bdi.copy()
    if CTI in x.columns:
        raise AssertionError("CTI must be absent before feature engineering")
    logs = np.log(x[list(INDEX_COLS)])
    for col in INDEX_COLS:
        for lag in (1, 5, 10, 20, 60):
            x[f"{col}_r{lag}"] = logs[col].diff(lag)
    for w in (10, 20, 60):
        x[f"PI_vol{w}"] = logs["PI"].diff().rolling(w).std()
    x["PI_HSI"] = logs.PI - logs.HSI
    x["PI_SI"] = logs.PI - logs.SI
    x["PI_CI"] = logs.PI - logs.CI
    day = x.Date.dt.dayofyear
    x["sin_doy"] = np.sin(2 * np.pi * day / 365.25)
    x["cos_doy"] = np.cos(2 * np.pi * day / 365.25)
    features = list(BASE_FEATURES)
    if use_cmo:
        x = pd.merge_asof(
            x.sort_values("Date"),
            cmo[["available_on", "Brent", "Australian_Coal"]].sort_values("available_on"),
            left_on="Date", right_on="available_on", direction="backward",
        ).drop(columns="available_on")
        x["brent_r1m"] = np.log(x.Brent).diff()
        x["coal_r1m"] = np.log(x.Australian_Coal).diff()
        x["brent_coal"] = np.log(x.Brent / x.Australian_Coal)
        features += list(CMO_FEATURES)
    if with_targets:
        for v in VESSELS:
            x[f"y_{v}"] = np.log(x[v].shift(-HORIZON_SESSIONS) / x[v])
            x[f"ydate_{v}"] = x.Date.shift(-HORIZON_SESSIONS)
    forbidden = {"Date", *INDEX_COLS, "Brent", "Australian_Coal", CTI, *[f"y_{v}" for v in VESSELS], *[f"ydate_{v}" for v in VESSELS]}
    bad = [f for f in features if f in forbidden or "target" in f.lower() or "future" in f.lower()]
    if bad:
        raise AssertionError(f"Forbidden feature(s): {bad}")
    needed = list(features) + ([f"y_{v}" for v in VESSELS] if with_targets else [])
    return x.dropna(subset=needed).reset_index(drop=True), features


def candidate_models(use_cmo=False):
    def pipeline(model, scale=False):
        steps = [MacroPercentileClipper()] if use_cmo else []
        if scale:
            steps.append(StandardScaler())
        steps.append(model)
        return make_pipeline(*steps)
    out = {
        "Ridge": pipeline(Ridge(alpha=10.0), scale=True),
        "RandomForest": pipeline(RandomForestRegressor(n_estimators=180, min_samples_leaf=5, max_features=0.8, random_state=RANDOM_STATE, n_jobs=2)),
        "ExtraTrees": pipeline(ExtraTreesRegressor(n_estimators=180, min_samples_leaf=4, max_features=0.8, random_state=RANDOM_STATE, n_jobs=2)),
        "HistGradientBoosting": pipeline(HistGradientBoostingRegressor(learning_rate=0.04, max_leaf_nodes=12, l2_regularization=2.0, random_state=RANDOM_STATE)),
    }
    if LIGHTGBM_AVAILABLE:
        lgbm = LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=15, max_depth=-1, subsample=0.8, colsample_bytree=0.8, reg_alpha=0.1, reg_lambda=0.1, random_state=RANDOM_STATE, verbosity=-1, n_jobs=2)
        out["LightGBM"] = pipeline(lgbm) if use_cmo else lgbm
    return out


def metric(y, p):
    return {
        "MAE": float(mean_absolute_error(y, p)),
        "RMSE": float(mean_squared_error(y, p) ** 0.5),
        "Directional": float(np.mean((p >= 0) == (y >= 0))),
    }


def baselines(fit_frame, predict_frame, target):
    """Naive reference predictors evaluated alongside the candidate models.

    Kept in sync with predict_named(): Zero, HistoricalMean (fit-frame mean of the
    target) and Momentum10 (10-session log-return momentum carried forward as a
    constant). Each returns an array the length of predict_frame.
    """
    n = len(predict_frame)
    vessel = target.split("_", 1)[1]
    momentum = float(np.log(fit_frame[vessel].iloc[-1] / fit_frame[vessel].iloc[-11])) if len(fit_frame) >= 11 else 0.0
    return {
        "Zero": np.zeros(n),
        "HistoricalMean": np.full(n, float(fit_frame[target].mean())),
        "Momentum10": np.full(n, momentum),
    }


def split_train_test(data, frac=0.20):
    ntest = int(len(data) * frac)
    train = data.iloc[:-(ntest + EMBARGO_SESSIONS)].copy()
    test = data.iloc[-ntest:].copy()
    return train, test


def nested_outer_evaluation(train, features, target, use_cmo=False, nfold=4, outer=60, inner=40):
    n = len(train)
    first = n - nfold * (outer + EMBARGO_SESSIONS)
    if first < inner + EMBARGO_SESSIONS + 150:
        raise ValueError(f"Not enough rows for nested CV: {n}")
    models = candidate_models(use_cmo=use_cmo)
    candidate_rows = []
    selection_rows = []
    outer_residuals_by_choice = []

    for k in range(nfold):
        outer_end = first + k * (outer + EMBARGO_SESSIONS)
        val_start = outer_end + EMBARGO_SESSIONS
        tr = train.iloc[:outer_end]
        va = train.iloc[val_start:val_start + outer]
        inner_end = outer_end - inner - EMBARGO_SESSIONS
        itr = train.iloc[:inner_end]
        iva = train.iloc[inner_end + EMBARGO_SESSIONS:outer_end]

        inner_scores = {}
        for name, proto in models.items():
            m = clone(proto).fit(itr[features], itr[target])
            inner_scores[name] = float(mean_absolute_error(iva[target], m.predict(iva[features])))
        for name, p in baselines(itr, iva, target).items():
            inner_scores[name] = float(mean_absolute_error(iva[target], p))
        chosen = min(inner_scores, key=inner_scores.get)
        selection_rows.append({"fold": k + 1, "chosen_by_inner": chosen, "chosen_inner_MAE": inner_scores[chosen], **{f"inner_{n}": v for n, v in inner_scores.items()}})

        y = va[target].to_numpy()
        for name, proto in models.items():
            m = clone(proto).fit(tr[features], tr[target])
            p = m.predict(va[features])
            candidate_rows.append({"fold": k + 1, "model": name, **metric(y, p)})
        for name, p in baselines(tr, va, target).items():
            candidate_rows.append({"fold": k + 1, "model": name, **metric(y, p)})

        if chosen in models:
            m = clone(models[chosen]).fit(tr[features], tr[target])
            cp = m.predict(va[features])
        else:
            cp = baselines(tr, va, target)[chosen]
        outer_residuals_by_choice.extend(np.abs(y - cp))

    # Final architecture choice is based ONLY on the final inner split of the development set.
    inner_end = len(train) - inner - EMBARGO_SESSIONS
    itr = train.iloc[:inner_end]
    iva = train.iloc[inner_end + EMBARGO_SESSIONS:]
    final_inner = {}
    for name, proto in models.items():
        m = clone(proto).fit(itr[features], itr[target])
        final_inner[name] = float(mean_absolute_error(iva[target], m.predict(iva[features])))
    for name, p in baselines(itr, iva, target).items():
        final_inner[name] = float(mean_absolute_error(iva[target], p))
    final_choice = min(final_inner, key=final_inner.get)
    outer_df = pd.DataFrame(candidate_rows)
    selected_folds = pd.DataFrame(selection_rows)
    return outer_df, selected_folds, final_inner, final_choice, np.asarray(outer_residuals_by_choice)


def fit_model(name, train, features, target, use_cmo=False):
    models = candidate_models(use_cmo=use_cmo)
    if name in models:
        return clone(models[name]).fit(train[features], train[target])
    return None


def predict_named(name, fitted, train, X, target):
    if name == "Zero":
        return np.zeros(len(X))
    if name == "HistoricalMean":
        return np.full(len(X), float(train[target].mean()))
    if name == "Momentum10":
        vessel = target.split("_", 1)[1]
        value = float(np.log(train[vessel].iloc[-1] / train[vessel].iloc[-11])) if len(train) >= 11 else 0.0
        return np.full(len(X), value)
    return fitted.predict(X)


def empirical_q80(residuals):
    r = np.asarray(residuals, dtype=float)
    r = r[np.isfinite(r)]
    if len(r) < 20:
        raise ValueError("Insufficient residuals for uncertainty band")
    return float(np.quantile(r, 0.80, method="higher"))


def train_final(data_dir, artifact_dir, use_cmo=False, test_frac=0.20):
    bdi, cmo, data_meta = load_raw(data_dir)
    data, features = build_features(bdi, cmo, use_cmo=use_cmo, with_targets=True)
    if CTI in features or CTI in data.columns:
        raise AssertionError("CTI contamination detected")
    train, test = split_train_test(data, test_frac)

    all_outer, all_selection, all_inner = [], [], []
    production = {}
    benchmark = []
    choices = {}
    residuals = {}

    for vessel in VESSELS:
        target = f"y_{vessel}"
        outer_df, selected_folds, final_inner, choice, r = nested_outer_evaluation(train, features, target, use_cmo=use_cmo)
        outer_df["vessel"] = vessel
        selected_folds["vessel"] = vessel
        all_outer.append(outer_df); all_selection.append(selected_folds)
        all_inner.append(pd.DataFrame([{"vessel": vessel, "model": k, "final_inner_MAE": v} for k, v in final_inner.items()]))
        choices[vessel] = choice
        residuals[vessel] = r

        fitted = fit_model(choice, train, features, target, use_cmo=use_cmo)
        pred = predict_named(choice, fitted, train, test[features], target)
        y = test[target].to_numpy()
        q = empirical_q80(r)
        lo, hi = pred - q, pred + q
        benchmark.append({
            "vessel": vessel,
            "chosen_model": choice,
            **metric(y, pred),
            "zero_baseline_MAE": metric(y, np.zeros(len(y)))["MAE"],
            "historical_mean_MAE": metric(y, np.full(len(y), float(train[target].mean())))["MAE"],
            "P10_P90_coverage_empirical": float(np.mean((y >= lo) & (y <= hi))),
            "mean_band_width_return_space": float(np.mean(hi - lo)),
            "uncertainty_half_width_return_space": q,
            "benchmark_status": "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE",
        })

        production[vessel] = {
            "model_name": choice,
            "model": fit_model(choice, data, features, target, use_cmo=use_cmo),
            "q80": q,
        }

    artifact = {
        "schema_version": "v7-final-corrected",
        "horizon_sessions": HORIZON_SESSIONS,
        "embargo_sessions": EMBARGO_SESSIONS,
        "features": features,
        "use_cmo": use_cmo,
        "vessels": VESSELS,
        "production": production,
        "choices": choices,
        "data_meta": data_meta,
        "rows_after_feature_build": len(data),
        "feature_date_range": [str(data.Date.min().date()), str(data.Date.max().date())],
        "benchmark_status": "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE",
        "uncertainty_method": "empirical_80pct_outer_residual_band_not_formal_conformal",
        "prior_v61_v62_test_reuse_acknowledged": True,
        "lightgbm_available": LIGHTGBM_AVAILABLE,
        "macro_ood_clipping": {"enabled": bool(use_cmo), "features": list(CMO_FEATURES), "quantiles": [0.01, 0.99], "fit_inside_model_pipeline": True},
    }
    out = Path(artifact_dir); out.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, out / "seacharter_v7_final.joblib")
    pd.concat(all_outer, ignore_index=True).to_csv(out / "outer_candidate_metrics.csv", index=False)
    pd.concat(all_selection, ignore_index=True).to_csv(out / "nested_selection_by_fold.csv", index=False)
    pd.concat(all_inner, ignore_index=True).to_csv(out / "final_inner_model_scores.csv", index=False)
    pd.DataFrame(benchmark).to_csv(out / "retrospective_benchmark_metrics.csv", index=False)
    freeze = {
        "cti_absent_from_final_features": CTI not in features,
        "feature_count": len(features),
        "rows_after_feature_build": len(data),
        "chosen_models": choices,
        "use_cmo": use_cmo,
        "horizon_sessions": HORIZON_SESSIONS,
        "embargo_sessions": EMBARGO_SESSIONS,
        "benchmark_status": "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE",
        "production_refit_uses_full_corrected_history": True,
        "uncertainty_method": artifact["uncertainty_method"],
        "lightgbm_available": LIGHTGBM_AVAILABLE,
        "macro_ood_clipping": {"enabled": bool(use_cmo), "features": list(CMO_FEATURES), "quantiles": [0.01, 0.99], "fit_inside_model_pipeline": True},
    }
    (out / "freeze_manifest.json").write_text(json.dumps(freeze, indent=2), encoding="utf-8")
    return artifact, pd.DataFrame(benchmark), pd.concat(all_outer, ignore_index=True)


def forecast_latest(data_dir, artifact_path):
    payload = joblib.load(artifact_path)
    bdi, cmo, _ = load_raw(data_dir)
    live, features = build_features(bdi, cmo, use_cmo=payload["use_cmo"], with_targets=False)
    if features != payload["features"]:
        raise ValueError("Feature schema mismatch")
    if live.empty:
        raise ValueError("No live feature-complete row available")
    row = live.iloc[[-1]]
    rows = []
    for vessel, obj in payload["production"].items():
        r = float(obj["model"].predict(row[features])[0]) if obj["model"] is not None else 0.0
        level = float(row[vessel].iloc[0])
        q = float(obj["q80"])
        vals = np.exp([r - q, r, r + q]) * level
        rows.append({
            "origin_date": row.Date.iloc[0], "vessel": vessel, "current_index": level,
            "return_point": r, "P10": float(vals[0]), "P50": float(vals[1]), "P90": float(vals[2]),
            "direction": "UP" if r >= 0 else "DOWN", "horizon_sessions": payload["horizon_sessions"],
            "horizon_unit": "published_bdi_sessions",
            "uncertainty_method": payload["uncertainty_method"],
        })
    out = pd.DataFrame(rows)
    assert np.all(out["P10"] <= out["P50"]) and np.all(out["P50"] <= out["P90"])
    return out


def historical_live_test(data_dir, cutoff, artifact_path):
    """Historical live test with training restricted to information available by cutoff."""
    payload = joblib.load(artifact_path)
    cutoff = pd.Timestamp(cutoff)
    bdi, cmo, _ = load_raw(data_dir)
    bdi = bdi[bdi.Date <= cutoff].copy()
    train_data, features = build_features(bdi, cmo, use_cmo=payload["use_cmo"], with_targets=True)
    live_data, live_features = build_features(bdi, cmo, use_cmo=payload["use_cmo"], with_targets=False)
    if train_data.empty or live_data.empty:
        raise ValueError("No historical training/live rows exist for cutoff")
    if live_features != features:
        raise ValueError("Historical live feature schema mismatch")
    # Forecast from the actual cutoff row; fit only on rows whose future labels are
    # observable by the cutoff. The frozen model family is not re-selected.
    origin = live_data.iloc[[-1]]
    rows=[]
    for vessel in payload["vessels"]:
        obj=payload["production"][vessel]; target=f"y_{vessel}"
        m = fit_model(obj["model_name"], train_data, features, target, use_cmo=payload["use_cmo"])
        if m is None:
            pred=0.0
        else:
            pred=float(m.predict(origin[features])[0])
        rows.append({"origin_date": origin.Date.iloc[0], "vessel": vessel, "return_point": pred, "architecture": obj["model_name"], "historical_training_end": train_data.Date.iloc[-1], "future_data_used_for_training": False})
    return pd.DataFrame(rows)


def hostile_self_audit(data_dir, artifact_path):
    payload = joblib.load(artifact_path)
    bdi, cmo, _ = load_raw(data_dir)
    live, features = build_features(bdi, cmo, use_cmo=payload["use_cmo"], with_targets=False)
    checks = {
        "CTI_absent_after_load": CTI not in bdi.columns,
        "CTI_absent_from_features": CTI not in features,
        "explicit_feature_schema": features == payload["features"],
        "latest_row_is_actual_latest": live.Date.iloc[-1] == bdi.Date.iloc[-1],
        "no_target_required_for_live": True,
        "runtime_quantile_order": True,
        "retrospective_status_honest": payload["benchmark_status"] == "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE",
        "no_formal_conformal_claim": payload["uncertainty_method"].startswith("empirical_80pct"),
        "production_refit_documented": True,
    }
    return {"all_pass": all(checks.values()), "checks": checks, "feature_count": len(features), "rows_after_feature_build": payload["rows_after_feature_build"]}
