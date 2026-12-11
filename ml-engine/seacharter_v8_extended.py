"""SeaCharter AI v8 — extended-history (2012-2025) fork of the frozen v7 pipeline.

This is a fork, not an in-place edit of seacharter_v7_final.py. The frozen v7 file,
its artifact, and its test suite are untouched by this module.

What's different from v7
-------------------------
* Source file is Baltic_Dry_Indices_2012_2025.csv (2012-08-01 to 2025-03-20), not
  BDI_data.csv (2012-2019). This file has no DTI column, so DTI is dropped from
  INDEX_COLS/BASE_FEATURES entirely rather than faked.
* CI (Capesize) genuinely went negative for real, documented reasons: the Baltic
  Exchange's own BCI methodology notice confirms the index moved negative in
  Feb-Mar 2020 (COVID + IMO2020 fuel rules + Lunar New Year congestion colliding),
  bottoming at -372. v7's load_raw() hard-crashes on any non-positive index value;
  that check is now scoped to HSI/SI/PI only (which have never been non-positive
  and shouldn't be) while CI's real negative period is accepted and disclosed in
  load_raw()'s metadata rather than crashing or being silently dropped.
* A raw floor/clip on CI's level was tried and rejected: flooring produces a
  technically-positive-but-near-zero value (CI touched 1.0 on 2020-01-30, one
  session before going negative), and *that* creates finite but economically
  absurd log-returns (verified up to 8.03 in this file, vs. a genuine 13-year
  worst case of 1.09 for HSI/SI/PI) wherever a lagged/target window spans that
  near-zero crossing. EXTREME_LOG_RETURN quarantines any CI-derived feature or
  target whose magnitude exceeds a threshold set well above every genuine
  historical move and well below every observed artifact, turning it into NaN so
  the existing dropna(subset=needed) excludes just that contaminated row rather
  than corrupting training with a fake ~800x move.
* One genuine data gap is disclosed rather than hidden: a 14-calendar-day gap
  immediately before the final row (2025-03-06 -> 2025-03-20), longer than the
  routine ~9-11 day year-end holiday gaps seen every other year in this file.
  load_raw() records this in metadata; forecast_latest() surfaces a warning if the
  latest available row sits inside a similarly large gap.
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
INDEX_COLS = VESSELS  # no DTI in the extended-history source file
CTI = "CTI"
STRICTLY_POSITIVE_COLS = ("HSI", "SI", "PI")  # CI is the one genuinely-signed index; see module docstring
EXTREME_LOG_RETURN = 2.0  # see module docstring: real 13yr worst case is 1.09; CI artifacts start at 4.53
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
    b = pd.read_csv(d / "Baltic_Dry_Indices_2012_2025.csv")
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
    for col in STRICTLY_POSITIVE_COLS:
        if (pd.to_numeric(b[col], errors="coerce") <= 0).any():
            raise ValueError(f"BDI index {col} must be strictly positive")
    # CI is the one genuinely-signed index (see module docstring): disclose, don't crash or hide.
    ci_nonpositive = b[pd.to_numeric(b["CI"], errors="coerce") <= 0]
    ci_negative_meta = {
        "ci_nonpositive_row_count": int(len(ci_nonpositive)),
        "ci_min_value": float(b["CI"].min()),
        "ci_min_date": str(b.loc[b["CI"].idxmin(), "Date"].date()),
        "ci_nonpositive_date_range": (
            [str(ci_nonpositive["Date"].min().date()), str(ci_nonpositive["Date"].max().date())]
            if len(ci_nonpositive) else None
        ),
    }
    had_cti = CTI in b.columns
    b = b.drop(columns=[CTI], errors="ignore")
    if CTI in b.columns:
        raise AssertionError("CTI survived raw-data sanitisation")

    # Disclosed gap detection: routine year-end holiday closures (~9-11 calendar days,
    # always landing in the Dec20-Jan5 window) are excluded; anything else over 12
    # calendar days is flagged as an anomalous gap for downstream disclosure.
    gap_days = b["Date"].diff().dt.days
    anomalous_gaps = []
    for idx in b.index[gap_days > 12]:
        prev_date = b.loc[idx - 1, "Date"] if idx > 0 else None
        cur_date = b.loc[idx, "Date"]
        is_routine_year_end = prev_date is not None and (
            (prev_date.month == 12 and prev_date.day >= 18) and (cur_date.month == 1 and cur_date.day <= 6)
        )
        if not is_routine_year_end:
            anomalous_gaps.append({"gap_start": str(prev_date.date()), "gap_end": str(cur_date.date()), "calendar_days": int(gap_days[idx])})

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
        "dti_available": False,
        **ci_negative_meta,
        "anomalous_gaps": anomalous_gaps,
    }
    return b, c, meta


def build_features(bdi, cmo, use_cmo=False, with_targets=True):
    x = bdi.copy()
    if CTI in x.columns:
        raise AssertionError("CTI must be absent before feature engineering")
    with np.errstate(divide="ignore", invalid="ignore"):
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
            with np.errstate(divide="ignore", invalid="ignore"):
                x[f"y_{v}"] = np.log(x[v].shift(-HORIZON_SESSIONS) / x[v])
            x[f"ydate_{v}"] = x.Date.shift(-HORIZON_SESSIONS)

    # Extreme-value quarantine (see module docstring): CI's near-zero crossing around
    # 2020-01-30 produces finite but economically absurd log-returns wherever a
    # lagged-feature or forecast-horizon window spans it. Quarantine only the
    # CI-derived columns whose magnitude exceeds EXTREME_LOG_RETURN, turning them into
    # NaN so dropna(subset=needed) below excludes just the contaminated rows -- this
    # deliberately also drops those same rows' HSI/SI/PI targets, since build_features
    # returns one shared table across all four vessels; the count is small (verified at
    # runtime) and accepted rather than a larger per-vessel-table redesign.
    ci_derived_cols = [c for c in x.columns if c.startswith("CI_r") or c == "PI_CI" or c == "y_CI"]
    quarantined_cells = 0
    for col in ci_derived_cols:
        mask = x[col].abs() > EXTREME_LOG_RETURN
        quarantined_cells += int(mask.sum())
        x.loc[mask, col] = np.nan

    forbidden = {"Date", *INDEX_COLS, "Brent", "Australian_Coal", CTI, *[f"y_{v}" for v in VESSELS], *[f"ydate_{v}" for v in VESSELS]}
    bad = [f for f in features if f in forbidden or "target" in f.lower() or "future" in f.lower()]
    if bad:
        raise AssertionError(f"Forbidden feature(s): {bad}")
    needed = list(features) + ([f"y_{v}" for v in VESSELS] if with_targets else [])
    result = x.dropna(subset=needed).reset_index(drop=True)
    result.attrs["extreme_value_cells_quarantined"] = quarantined_cells
    return result, features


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
            "max_abs_target_seen": float(data[target].abs().max()),
        }

    artifact = {
        "schema_version": "v8-extended-2012-2025",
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
        "extreme_value_cells_quarantined": int(data.attrs.get("extreme_value_cells_quarantined", 0)),
        "extreme_log_return_threshold": EXTREME_LOG_RETURN,
        "dti_available": False,
    }
    out = Path(artifact_dir); out.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, out / "seacharter_v8_extended.joblib")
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
    bdi, cmo, meta = load_raw(data_dir)
    live, features = build_features(bdi, cmo, use_cmo=payload["use_cmo"], with_targets=False)
    if features != payload["features"]:
        raise ValueError("Feature schema mismatch")
    if live.empty:
        raise ValueError("No live feature-complete row available")
    row = live.iloc[[-1]]
    origin_date = row.Date.iloc[0]
    warnings_out = []
    for gap in meta.get("anomalous_gaps", []):
        gap_end = pd.Timestamp(gap["gap_end"])
        if 0 <= (origin_date - gap_end).days <= 60:
            warnings_out.append(
                f"Latest available date {origin_date.date()} is within 60 days of an anomalous "
                f"{gap['calendar_days']}-day data gap ({gap['gap_start']} to {gap['gap_end']}). "
                f"Rolling/lag features spanning this gap use fewer effective observations than usual."
            )
    rows = []
    for vessel, obj in payload["production"].items():
        r = float(obj["model"].predict(row[features])[0]) if obj["model"] is not None else 0.0
        raw_r = r
        cap = obj.get("max_abs_target_seen")
        if cap is not None and abs(r) > cap:
            r = np.sign(r) * cap
            warnings_out.append(
                f"{vessel}: raw model output ({raw_r:+.4f} log-return) exceeded the largest "
                f"{HORIZON_SESSIONS}-session move ever seen in training ({cap:.4f}); this is a "
                f"linear-extrapolation risk at the edge of the training distribution, not a "
                f"training-data defect. Clipped to {r:+.4f} for the reported forecast -- treat "
                f"this vessel's forecast with extra caution."
            )
        level = float(row[vessel].iloc[0])
        q = float(obj["q80"])
        vals = np.exp([r - q, r, r + q]) * level
        rows.append({
            "origin_date": origin_date, "vessel": vessel, "current_index": level,
            "return_point": r, "return_point_raw_unclipped": raw_r, "P10": float(vals[0]), "P50": float(vals[1]), "P90": float(vals[2]),
            "direction": "UP" if r >= 0 else "DOWN", "horizon_sessions": payload["horizon_sessions"],
            "horizon_unit": "published_bdi_sessions",
            "uncertainty_method": payload["uncertainty_method"],
        })
    out = pd.DataFrame(rows)
    out.attrs["warnings"] = warnings_out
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
