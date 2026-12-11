from __future__ import annotations
from pathlib import Path
from typing import Optional
import numpy as np
import pandas as pd
import joblib

import seacharter_v7_final as _v7_backend
import seacharter_v8_extended as _v8_backend
from seacharter_decision_engine import (
    EconomicsAssumptions, optimize_vessel, scenario_risk, risk_scenario_economics,
    match_idle_vessels, port_feasibility, resolve_route_distance_nm, FORECAST_INDEX_MAP,
)
from market_context import load_current_context, attach_freshness

PACKAGE_ROOT = Path(__file__).resolve().parent
DEFAULT_ECONOMICS = PACKAGE_ROOT / "config" / "economics_defaults.json"

# Model artifacts self-identify via a "schema_version" key so this integration layer
# can dispatch to the matching forecast module and recent-volatility source file
# rather than hardcoding a single frozen model. Adding a future vN artifact only
# requires one new entry here.
_MODEL_BACKENDS = {
    "v7-final-corrected": {
        "module": _v7_backend,
        "recent_volatility_file": "BDI_data.csv",
        "training_horizon_note": "trained on the 2012-2019 BDI history",
    },
    "v8-extended-2012-2025": {
        "module": _v8_backend,
        "recent_volatility_file": "Baltic_Dry_Indices_2012_2025.csv",
        "training_horizon_note": "trained on the extended 2012-2025 BDI history",
    },
}
DEFAULT_ARTIFACT_SCHEMA = "v8-extended-2012-2025"  # current production default
DEFAULT_ARTIFACT_PATH = PACKAGE_ROOT / "v8_final_artifacts" / "seacharter_v8_extended.joblib"


def forecast_latest(data_dir: str | Path, artifact_path: str | Path) -> pd.DataFrame:
    """Dispatches to the correct model backend by inspecting the artifact's declared
    schema_version, so this integration layer supports multiple frozen model
    generations without hardcoding one. Kept as a plain module-level function (not a
    closure/class) so it stays overridable via monkeypatch in tests exactly like the
    single-backend function it replaces.
    """
    payload = joblib.load(artifact_path)
    schema = payload.get("schema_version")
    backend = _MODEL_BACKENDS.get(schema)
    if backend is None:
        raise ValueError(
            f"Unrecognized model artifact schema_version: {schema!r}. "
            f"Known schemas: {sorted(_MODEL_BACKENDS)}"
        )
    out = backend["module"].forecast_latest(data_dir, artifact_path)
    # Carry backend metadata alongside any model-level warnings the underlying
    # forecast_latest() already attaches (e.g. v8's data-gap/clipping disclosures).
    # sea_charter_decision() reads both back off .attrs after this call, with
    # sensible v7-shaped defaults if a caller substitutes a mocked forecast_latest
    # that doesn't set them (see tests/test_integration.py).
    out.attrs.setdefault("warnings", [])
    out.attrs["recent_volatility_file"] = backend["recent_volatility_file"]
    out.attrs["training_horizon_note"] = backend["training_horizon_note"]
    return out


def load_default_economics(path: str | Path = DEFAULT_ECONOMICS) -> EconomicsAssumptions:
    return EconomicsAssumptions.from_json(path)


def _validate_forecast_frame(forecast: pd.DataFrame) -> pd.DataFrame:
    required={"vessel","horizon_sessions","return_point","current_index","P10","P50","P90","direction"}
    missing=required-set(forecast.columns)
    if missing:
        raise ValueError(f"Forecast output missing required columns: {sorted(missing)}")
    out=forecast.copy()
    if out.empty:
        raise ValueError("Forecast output is empty")
    keys=[]
    for idx,r in out.iterrows():
        h=float(r.horizon_sessions)
        if not np.isfinite(h) or not h.is_integer() or h <= 0:
            raise ValueError(f"Invalid forecast horizon at row {idx}")
        vals={k:float(r[k]) for k in ("return_point","current_index","P10","P50","P90")}
        if not all(np.isfinite(v) for v in vals.values()):
            raise ValueError(f"Forecast contains non-finite values at row {idx}")
        if min(vals["current_index"],vals["P10"],vals["P50"],vals["P90"]) <= 0:
            raise ValueError(f"Forecast levels must be positive at row {idx}")
        if not (vals["P10"] <= vals["P50"] <= vals["P90"]):
            raise ValueError(f"Forecast band is not monotone at row {idx}")
        implied=float(np.log(vals["P50"]/vals["current_index"]))
        if abs(implied-vals["return_point"]) > 1e-6:
            raise ValueError(f"Forecast return_point inconsistent with current_index/P50 at row {idx}")
        key=(str(r.vessel),int(h))
        if key in keys:
            raise ValueError(f"Duplicate forecast row: {key}")
        keys.append(key)
    return out


def _forecast_timing(forecast: pd.DataFrame, risk_aversion: float = 1.0) -> pd.DataFrame:
    if risk_aversion < 0 or not np.isfinite(risk_aversion):
        raise ValueError("risk_aversion must be a finite non-negative number")
    rows = []
    for _, r in forecast.iterrows():
        p10, p50, p90, current = map(float, [r.P10, r.P50, r.P90, r.current_index])
        if min(p10, p50, p90, current) <= 0:
            raise ValueError("Forecast levels must be positive")
        half_width = 0.5 * (abs(np.log(p50 / p10)) + abs(np.log(p90 / p50)))
        expected_return = float(r.return_point)
        score = expected_return - risk_aversion * half_width
        if score > 0.02: signal = "ENTER_BIAS"
        elif score < -0.02: signal = "WAIT_BIAS"
        else: signal = "HOLD_BIAS"
        rows.append({
            "vessel": r.vessel,
            "horizon_sessions": int(r.horizon_sessions),
            "expected_return": expected_return,
            "half_width": half_width,
            "timing_score": score,
            "signal": signal,
            "current_index": current,
            "expected_index_P50": p50,
            "uncertainty_pct_index": float((p90 - p10) / p50 * 100.0),
        })
    return pd.DataFrame(rows).sort_values("timing_score", ascending=False).reset_index(drop=True)


def _recent_volatility(data_dir: str | Path, vessel_map: dict[str, str], source_file: str) -> dict[str, float]:
    path = Path(data_dir) / source_file
    if not path.exists():
        return {k: 0.0 for k in vessel_map}
    b = pd.read_csv(path)
    b.columns = b.columns.str.strip()
    out = {}
    for forecast_vessel, source_col in vessel_map.items():
        if source_col not in b.columns:
            out[forecast_vessel] = 0.0
            continue
        x = pd.to_numeric(b[source_col], errors="coerce").dropna()
        # CI genuinely went negative for a real, documented period (see
        # seacharter_v8_extended's module docstring); log() of those cells is
        # legitimately undefined and becomes NaN, which dropna() below removes.
        # Silence the resulting RuntimeWarning the same way build_features() does
        # elsewhere in this codebase, rather than letting it leak to the caller.
        with np.errstate(invalid="ignore", divide="ignore"):
            ret = np.log(x).diff().dropna()
        out[forecast_vessel] = float(ret.tail(30).std()) if len(ret) >= 5 else 0.0
    return out


def sea_charter_decision(
    data_dir: str | Path,
    artifact_path: str | Path,
    origin: str,
    destination: str,
    cargo_tonnes: float,
    distance_nm: Optional[float] = None,
    assumptions: Optional[EconomicsAssumptions] = None,
    idle_vessels: Optional[pd.DataFrame] = None,
    cargo_book: Optional[pd.DataFrame] = None,
    risk_aversion: float = 1.0,
    require_booking_ready: bool = False,
    cargo_type: Optional[str] = None,
) -> dict:
    """Unified backend-facing snapshot. Forecasting is read-only; decisions are downstream."""
    assumptions = (assumptions or load_default_economics()).validate()
    if risk_aversion < 0 or not np.isfinite(risk_aversion):
        raise ValueError("risk_aversion must be a finite non-negative number")
    route_distance, route_distance_source, route_distance_confidence = resolve_route_distance_nm(origin, destination, distance_nm)
    if route_distance <= 0:
        raise ValueError("A positive laden route distance is required")

    forecast = _validate_forecast_frame(forecast_latest(data_dir, artifact_path))
    timing = _forecast_timing(forecast, risk_aversion)
    recent_volatility_file = forecast.attrs.get("recent_volatility_file", "BDI_data.csv")
    vol = _recent_volatility(data_dir, {v: v for v in forecast.vessel.unique()}, recent_volatility_file)

    feasibility = port_feasibility(origin, destination, cargo_tonnes, cargo_type)
    eco = optimize_vessel(
        origin, destination, cargo_tonnes, distance_nm, assumptions, forecast,
        require_booking_ready=require_booking_ready, cargo_type=cargo_type,
    )
    if not eco.empty:
        eco["rank"] = np.arange(1, len(eco) + 1)
    best = eco.iloc[0].to_dict() if not eco.empty else None
    feasible = feasibility[feasibility.status == "FEASIBLE"]
    candidates = feasibility[feasibility.status.isin(["FEASIBLE", "CONDITIONAL"])]

    top_vessel = best.get("vessel_class") if best else None
    fcode = FORECAST_INDEX_MAP.get(top_vessel, top_vessel)
    fr = forecast[forecast.vessel == fcode] if fcode else pd.DataFrame()
    if not fr.empty:
        point_return = float(fr.iloc[0].return_point)
        p10, p50, p90 = [float(fr.iloc[0][k]) for k in ("P10", "P50", "P90")]
        half_width = 0.5 * (np.log(p90 / p50) + np.log(p50 / p10)) if min(p10, p50, p90) > 0 else 0.0
        recent = float(vol.get(fcode, 0.0))
    else:
        point_return, half_width, recent = 0.0, 0.0, 0.0
    base_risk_score = float(max(0.0, min(100.0, (p90 - p10) / p50 * 100.0))) if not fr.empty else 0.0
    risk = scenario_risk(point_return, half_width, recent, str(top_vessel or "NA"))
    if best:
        risk = risk_scenario_economics(
            origin, destination, cargo_tonnes, str(top_vessel), route_distance, assumptions,
            point_return, half_width, recent, base_risk_score=base_risk_score,
        )

    idle = match_idle_vessels(idle_vessels, cargo_book, assumptions, require_booking_ready=require_booking_ready) if idle_vessels is not None and cargo_book is not None else pd.DataFrame()
    market = attach_freshness(load_current_context(data_dir))

    warnings = [
        "Port FEASIBLE means known geometry/cargo constraints pass; it is not a booking approval.",
        "CONDITIONAL means at least one required berth/UKC/terminal condition remains unknown or approval-dependent.",
        "Economic assumptions are configurable demo inputs unless replaced with approved commercial data.",
        "Market-entry signals are decision-support biases from the available forecast horizon, not guaranteed optimal windows.",
        "Bull/base/bear risk cases are stress scenarios, not probabilities. Scenario freight uses a configurable BDI-linked proxy, not a route-specific freight forecast.",
        "Configured route distances and great-circle fallbacks are planning-only estimates unless replaced by operator/approved sea-route data.",
        f"The forecasting model is {forecast.attrs.get('training_horizon_note', 'trained on the 2012-2019 BDI history')}; "
        f"treat any move near or beyond the training era's historical extremes with extra caution.",
    ]
    if route_distance_confidence == "planning_only":
        warnings.append("Route distance is planning-only; do not use it as a navigational voyage distance for booking or execution.")
    if require_booking_ready and eco.empty:
        warnings.append("No booking-ready vessel candidate is available from the current explicitly verified port profiles.")
    if best and str(best.get("port_status")) == "CONDITIONAL":
        warnings.append("Recommended vessel is CONDITIONAL: no known hard constraint fails, but terminal/berth/operational verification is still required.")
    # Model-level warnings (e.g. data-gap proximity, out-of-distribution prediction
    # clipping) come from forecast_latest() itself via DataFrame.attrs and must be
    # surfaced here -- .to_dict("records") below does not carry attrs, so this is the
    # only place they reach the caller.
    warnings.extend(forecast.attrs.get("warnings", []))

    return {
        "schema_version": "sea-charter-decision-v3",
        "route": {
            "origin": origin, "destination": destination, "cargo_tonnes": float(cargo_tonnes),
            "cargo_type": cargo_type or "UNKNOWN", "distance_nm": route_distance,
            "distance_source": route_distance_source, "distance_confidence": route_distance_confidence,
        },
        "forecast": forecast.to_dict("records"),
        "timing": timing.to_dict("records"),
        "route_economics": eco.to_dict("records"),
        "recommended_vessel": best,
        "feasibility": feasibility.to_dict("records"),
        "feasible_vessels": feasible.to_dict("records"),
        "candidate_vessels": candidates.to_dict("records"),
        "risk": risk,
        "idle_matches": idle.to_dict("records"),
        "market_context": market,
        "economic_assumptions": assumptions.__dict__,
        "warnings": warnings,
    }
