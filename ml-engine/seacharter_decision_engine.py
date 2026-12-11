"""SeaCharter AI decision engine — hardened Phase 2/3.

The module is downstream of the frozen v7 ML layer.  It provides decision support
for vessel selection, voyage economics, port/berth feasibility, market timing,
risk stress testing and idle-vessel matching.

Important boundaries:
- Commercial defaults are illustrative unless replaced by approved data.
- Port geometry is not the same thing as booking approval.
- Great-circle distance is a planning fallback, never a navigational distance.
- BDI-derived stress scenarios are explicitly proxies; they are not route-freight forecasts.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional, Iterable, Mapping
from numbers import Real
import json
import math

import numpy as np
import pandas as pd

PACKAGE_ROOT = Path(__file__).resolve().parent
PORT_CONFIG_PATH = PACKAGE_ROOT / "config" / "ports.json"
ROUTE_CONFIG_PATH = PACKAGE_ROOT / "config" / "route_distances.json"

VESSEL_SPECS = {
    "HSI": {"name":"Handysize", "dwt_min":15000, "dwt_max":40000, "draft_m":10.5, "loa_m":190, "beam_m":29.0, "speed_kn":12.0, "laden_consumption_mt_day":22.0, "ballast_consumption_mt_day":20.0},
    "SI": {"name":"Supramax", "dwt_min":40000, "dwt_max":65000, "draft_m":12.5, "loa_m":200, "beam_m":32.5, "speed_kn":12.5, "laden_consumption_mt_day":26.0, "ballast_consumption_mt_day":23.0},
    "PI": {"name":"Panamax", "dwt_min":65000, "dwt_max":100000, "draft_m":14.5, "loa_m":229, "beam_m":32.3, "speed_kn":12.5, "laden_consumption_mt_day":30.0, "ballast_consumption_mt_day":26.0},
    "CI": {"name":"Capesize", "dwt_min":90000, "dwt_max":180000, "draft_m":18.0, "loa_m":300, "beam_m":45.0, "speed_kn":13.0, "laden_consumption_mt_day":55.0, "ballast_consumption_mt_day":48.0},
    "CI_NCM": {"name":"Newcastlemax", "dwt_min":180000, "dwt_max":211000, "draft_m":16.0, "loa_m":300, "beam_m":48.0, "speed_kn":12.5, "laden_consumption_mt_day":60.0, "ballast_consumption_mt_day":52.0},
}
FORECAST_INDEX_MAP = {"CI_NCM":"CI"}


def _load_json_object(path: str | Path, label: str) -> dict:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"{label} file not found: {p}")
    payload = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{label} must be a JSON object")
    return payload


# Single source of truth for ports and routes.
PORTS = _load_json_object(PORT_CONFIG_PATH, "Port configuration")
ROUTE_DISTANCES = _load_json_object(ROUTE_CONFIG_PATH, "Route-distance configuration")

def _route_entries() -> dict:
    return {k: v for k, v in ROUTE_DISTANCES.items() if not str(k).startswith("_")}


def _validate_configuration() -> None:
    if not PORTS:
        raise ValueError("Port configuration cannot be empty")
    for name, port in PORTS.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Port names must be non-empty strings")
        if not isinstance(port, dict):
            raise ValueError(f"Port record {name!r} must be an object")
        for key in ("booking_ready", "requires_ukc_check", "requires_terminal_approval", "daylight_only"):
            if key in port and not isinstance(port[key], bool):
                raise ValueError(f"Port {name!r} {key} must be a JSON boolean")
        if "confidence" in port and (not isinstance(port["confidence"], str) or not port["confidence"].strip()):
            raise ValueError(f"Port {name!r} confidence must be a non-empty string")
        if "source" in port and (not isinstance(port["source"], str) or not port["source"].strip()):
            raise ValueError(f"Port {name!r} source must be a non-empty string")
        scope = port.get("constraint_scope", "port_reference_indicative")
        if scope not in {"berth_or_terminal_operational", "port_reference_indicative", "unknown"}:
            raise ValueError(f"Port {name!r} has unsupported constraint_scope: {scope!r}")
        if "coordinates" in port:
            coords = port["coordinates"]
            if not isinstance(coords, (list, tuple)) or len(coords) != 2:
                raise ValueError(f"Port {name!r} coordinates must be [lat, lon]")
            lat, lon = (_finite_coordinate(coords[0], f"{name}.latitude"), _finite_coordinate(coords[1], f"{name}.longitude"))
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError(f"Port {name!r} has invalid coordinates")
        for key in ("max_draft_m", "max_loa_m", "max_beam_m"):
            if port.get(key) is not None:
                value = _finite(port[key], f"{name}.{key}")
                if value <= 0:
                    raise ValueError(f"Port {name!r} {key} must be positive when supplied")
    for key, item in _route_entries().items():
        if not isinstance(item, dict):
            raise ValueError(f"Route {key!r} must be an object")
        if "distance_nm" not in item:
            raise ValueError(f"Route {key!r} is missing distance_nm")
        d = _finite(item.get("distance_nm"), f"route {key} distance_nm")
        if d <= 0:
            raise ValueError(f"Route {key!r} distance_nm must be positive")
        if "symmetric" in item and not isinstance(item["symmetric"], bool):
            raise ValueError(f"Route {key!r} symmetric must be boolean")
        if not isinstance(item.get("source"), str) or not item.get("source", "").strip():
            raise ValueError(f"Route {key!r} needs source provenance")
        if item.get("distance_type") not in {"planning_geodesic_estimate", "approved_sea_route"}:
            raise ValueError(f"Route {key!r} has unsupported distance_type")


def _finite(value: object, name: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{name} must be numeric, not boolean")
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric") from None
    if not math.isfinite(x):
        raise ValueError(f"{name} must be finite")
    return x


def _strict_number(value: object, name: str) -> float:
    """Accept real numeric scalars only; reject numeric-looking strings and booleans."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real numeric value, not {type(value).__name__}")
    x = float(value)
    if not math.isfinite(x):
        raise ValueError(f"{name} must be finite")
    return x


@dataclass(frozen=True)
class EconomicsAssumptions:
    fuel_price_usd_mt: float = 550.0
    freight_rate_usd_t: float = 25.0
    port_cost_usd: float = 120_000.0
    canal_cost_usd: float = 0.0
    daily_opex_usd: float = 18_000.0
    insurance_percent_revenue: float = 0.003
    other_voyage_cost_usd: float = 75_000.0
    loading_days: float = 1.5
    discharge_days: float = 2.0
    weather_contingency_days: float = 1.0
    ballast_days_factor: float = 0.50
    risk_penalty_fraction: float = 0.10
    carbon_cost_usd_t_fuel: float = 0.0
    port_wait_days: float = 0.0
    bdi_freight_proxy_beta: float = 0.50

    def validate(self) -> "EconomicsAssumptions":
        nonnegative = [
            "fuel_price_usd_mt", "freight_rate_usd_t", "port_cost_usd", "canal_cost_usd",
            "daily_opex_usd", "insurance_percent_revenue", "other_voyage_cost_usd",
            "loading_days", "discharge_days", "weather_contingency_days", "ballast_days_factor",
            "risk_penalty_fraction", "carbon_cost_usd_t_fuel", "port_wait_days", "bdi_freight_proxy_beta",
        ]
        for name in nonnegative:
            x = _strict_number(getattr(self, name), name)
            if x < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.insurance_percent_revenue > 1:
            raise ValueError("insurance_percent_revenue must be <= 1")
        if self.ballast_days_factor > 10:
            raise ValueError("ballast_days_factor is implausibly large")
        if self.risk_penalty_fraction > 1:
            raise ValueError("risk_penalty_fraction must be <= 1")
        if self.bdi_freight_proxy_beta > 5:
            raise ValueError("bdi_freight_proxy_beta is implausibly large")
        return self

    @classmethod
    def from_mapping(cls, values: Mapping[str, object]) -> "EconomicsAssumptions":
        if not isinstance(values, Mapping):
            raise ValueError("Economics configuration must be a mapping")
        allowed = {f.name for f in cls.__dataclass_fields__.values()}
        unknown = sorted(set(values) - allowed)
        if unknown:
            raise ValueError(f"Unknown economics assumption(s): {unknown}")
        return cls(**dict(values)).validate()

    @classmethod
    def from_json(cls, path: str | Path) -> "EconomicsAssumptions":
        return cls.from_mapping(json.loads(Path(path).read_text(encoding="utf-8")))


def _validate_route_inputs(origin: str, destination: str, cargo_tonnes: float, cargo_type: Optional[str] = None) -> tuple[str, str, float, Optional[str]]:
    if origin not in PORTS or destination not in PORTS:
        raise ValueError(f"Unknown port. Known: {sorted(PORTS)}")
    cargo = _finite(cargo_tonnes, "cargo_tonnes")
    if cargo <= 0:
        raise ValueError("cargo_tonnes must be positive")
    ctype = None if cargo_type is None else str(cargo_type).strip()
    if ctype == "":
        ctype = None
    return origin, destination, cargo, ctype


def _port_evidence_label(confidence: str) -> tuple[int, str]:
    mapping = {
        "primary_source_verified": (5, "VERIFIED"),
        "primary_source_with_operational_verification": (4, "PRIMARY_REVIEW"),
        "primary_source_conditional": (3, "PRIMARY_CONDITIONAL"),
        "primary_terminal_source_conditional": (3, "PRIMARY_CONDITIONAL"),
        "public": (2, "PUBLIC"),
        "indicative": (1, "INDICATIVE"),
        "unknown": (0, "UNKNOWN"),
    }
    return mapping.get(str(confidence), (0, "UNKNOWN"))


def _cargo_matches_port(port: dict, cargo_type: Optional[str]) -> tuple[bool, bool, str]:
    """Return (hard_fail, unknown, advisory).

    Commodity mismatches are hard only when the commodity restriction is backed by
    strong primary/operational evidence (level >= 4). Indicative/secondary values
    can guide the screen but cannot create a hard rejection.
    """
    commodity = port.get("commodity")
    if commodity is None:
        return False, False, ""
    evidence_level, _ = _port_evidence_label(port.get("confidence", "unknown"))
    if cargo_type is None:
        return False, True, f"{port.get('commodity')} berth/terminal cargo compatibility requires cargo_type confirmation"
    a = str(commodity).strip().lower()
    b = str(cargo_type).strip().lower()
    aliases = {
        "coking coal": {"coking coal", "metallurgical coal", "met coal"},
        "thermal coal": {"thermal coal", "steam coal"},
    }
    allowed = aliases.get(a, {a})
    if b not in allowed:
        note = f"cargo_type {cargo_type!r} incompatible with berth commodity {commodity!r}"
        if evidence_level >= 4:
            return True, False, note
        return False, True, note + "; commodity restriction is not primary-verified"
    return False, False, ""


def port_feasibility(origin: str, destination: str, cargo_tonnes: float, cargo_type: Optional[str] = None) -> pd.DataFrame:
    """Evaluate vessel/berth compatibility with explicit evidence semantics.

    geometry_status:
      PASS / FAIL / UNKNOWN
    status:
      FEASIBLE only when required geometry + cargo compatibility are known and pass;
      CONDITIONAL when no known hard constraint fails but some required information
      or approval is outstanding; INFEASIBLE when a known hard constraint fails.
    booking_status is intentionally separate from geometry.
    """
    origin, destination, cargo_tonnes, cargo_type = _validate_route_inputs(origin, destination, cargo_tonnes, cargo_type)
    rows = []
    for code, spec in VESSEL_SPECS.items():
        reasons: list[str] = []
        advisories: list[str] = []
        unknown = False
        cargo_hard_fail, cargo_unknown, cargo_note = _cargo_matches_port(PORTS[origin], cargo_type)
        if cargo_note:
            (reasons if cargo_hard_fail else advisories).append(cargo_note)
        unknown |= cargo_unknown
        cargo_hard_fail, cargo_unknown, cargo_note = _cargo_matches_port(PORTS[destination], cargo_type)
        if cargo_note:
            (reasons if cargo_hard_fail else advisories).append(cargo_note)
        unknown |= cargo_unknown

        for endpoint in (origin, destination):
            p = PORTS[endpoint]
            for dim, key, unit in (("draft_m", "max_draft_m", "m"), ("loa_m", "max_loa_m", "m"), ("beam_m", "max_beam_m", "m")):
                lim = p.get(key)
                if lim is None:
                    unknown = True
                    advisories.append(f"{endpoint} {dim} requires terminal/berth-specific vetting")
                else:
                    lim_f = _finite(lim, f"{endpoint}.{key}")
                    evidence_level, _ = _port_evidence_label(p.get("confidence", "unknown"))
                    scope = p.get("constraint_scope", "unknown")
                    # Only verified berth/terminal constraints can create a hard pass/fail.
                    # Indicative/public port references are planning constraints and keep
                    # the candidate CONDITIONAL even when the vessel fits the number.
                    if evidence_level < 4 or scope != "berth_or_terminal_operational":
                        unknown = True
                        advisories.append(
                            f"{endpoint} {dim} uses non-verified planning limit {lim_f} {unit}; terminal/berth confirmation required"
                        )
                    elif spec[dim] > lim_f:
                        reasons.append(f"{endpoint} {dim} {spec[dim]} > verified limit {lim_f} {unit}")
            if p.get("requires_ukc_check"):
                unknown = True
                advisories.append(f"{endpoint} requires operational UKC/vessel verification")
            if p.get("requires_terminal_approval"):
                unknown = True
                advisories.append(f"{endpoint} requires terminal/operator approval")
            if p.get("daylight_only"):
                advisories.append(f"{endpoint} daylight-operation restriction should be scheduled")

        cargo_min = 0.40 * spec["dwt_min"]
        if not cargo_min <= cargo_tonnes <= spec["dwt_max"]:
            reasons.append(f"cargo {cargo_tonnes:,.0f}t outside workable {cargo_min:,.0f}-{spec['dwt_max']:,.0f}t band")

        confidence = min(_port_evidence_label(PORTS[e].get("confidence", "unknown"))[0] for e in (origin, destination))
        confidence_label = {5:"VERIFIED",4:"PRIMARY_REVIEW",3:"PRIMARY_CONDITIONAL",2:"PUBLIC",1:"INDICATIVE",0:"UNKNOWN"}[confidence]
        if reasons:
            status = "INFEASIBLE"
            geometry_status = "FAIL"
        elif unknown:
            status = "CONDITIONAL"
            geometry_status = "UNKNOWN"
        else:
            status = "FEASIBLE"
            geometry_status = "PASS"

        booking_ready = all(bool(PORTS[e].get("booking_ready", False)) for e in (origin, destination))
        if status == "FEASIBLE" and booking_ready:
            booking_status = "BOOKING_READY"
        elif status == "FEASIBLE":
            booking_status = "OPERATOR_REVIEW"
        elif status == "CONDITIONAL":
            booking_status = "TERMINAL_VETTING_REQUIRED"
        else:
            booking_status = "INFEASIBLE"

        rows.append({
            "vessel_class": code,
            "name": spec["name"],
            "status": status,
            "geometry_status": geometry_status,
            "evidence_status": confidence_label,
            "booking_status": booking_status,
            "data_confidence": confidence_label,
            "cargo_type": cargo_type or "UNKNOWN",
            "origin_source": PORTS[origin].get("source"),
            "destination_source": PORTS[destination].get("source"),
            "reasons": "; ".join(reasons),
            "advisories": "; ".join(dict.fromkeys(advisories)),
        })
    return pd.DataFrame(rows)


def _route_key(origin: str, destination: str) -> str:
    return f"{origin} -> {destination}"


def resolve_route_distance_nm(origin: str, destination: str, explicit_distance_nm: Optional[float] = None) -> tuple[float, str, str]:
    """Resolve distance with source/provenance.

    Priority: explicit operator route distance > configured route table > same-port zero
    > great-circle planning fallback.  The fallback is never labelled as a sailing
    distance.
    """
    if origin not in PORTS or destination not in PORTS:
        raise ValueError(f"Unknown port. Known: {sorted(PORTS)}")
    if explicit_distance_nm is not None:
        d = _finite(explicit_distance_nm, "distance_nm")
        if d <= 0:
            raise ValueError("distance_nm must be positive")
        return d, "explicit_input", "operator_supplied"
    if origin == destination:
        return 0.0, "same_port", "exact"
    key = _route_key(origin, destination)
    routes = _route_entries()
    if key in routes:
        item = routes[key]
        d = _finite(item.get("distance_nm"), f"route {key} distance_nm")
        if d <= 0:
            raise ValueError(f"Configured route distance must be positive: {key}")
        return d, "configured_route_table", str(item.get("confidence", "UNKNOWN"))
    # Symmetric configured route if available.
    reverse = _route_key(destination, origin)
    if reverse in routes and routes[reverse].get("symmetric", True):
        item = routes[reverse]
        d = _finite(item.get("distance_nm"), f"route {reverse} distance_nm")
        if d <= 0:
            raise ValueError(f"Configured route distance must be positive: {reverse}")
        return d, "configured_route_table_symmetric", str(item.get("confidence", "UNKNOWN"))
    d = great_circle_distance_nm(origin, destination)
    return d, "great_circle_fallback", "planning_only"


def great_circle_distance_nm(origin: str, destination: str) -> float:
    if origin not in PORTS or destination not in PORTS:
        raise ValueError(f"Unknown port. Known: {sorted(PORTS)}")
    a, b = PORTS[origin].get("coordinates"), PORTS[destination].get("coordinates")
    if not (a and b):
        raise ValueError(f"Missing coordinates for port pair {origin!r} -> {destination!r}")
    lat1, lon1 = map(_finite_coordinate, a, ("latitude", "longitude"))
    lat2, lon2 = map(_finite_coordinate, b, ("latitude", "longitude"))
    if not (-90 <= lat1 <= 90 and -90 <= lat2 <= 90 and -180 <= lon1 <= 180 and -180 <= lon2 <= 180):
        raise ValueError("Invalid configured port coordinates")
    r = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = math.radians(lat2-lat1), math.radians(lon2-lon1)
    h = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dl/2)**2
    return float(2*r*math.asin(math.sqrt(min(1.0, h))))


def _finite_coordinate(v: object, name: str) -> float:
    return _finite(v, name)


_validate_configuration()


def port_distance_nm(origin: str, destination: str) -> float:
    """Backward-compatible distance helper; returns resolved planning distance."""
    return resolve_route_distance_nm(origin, destination)[0]


def _validate_distance(value: object, name: str = "distance_nm") -> float:
    d = _finite(value, name)
    if d <= 0:
        raise ValueError(f"{name} must be positive")
    return d


def voyage_economics(origin: str, destination: str, cargo_tonnes: float, vessel_class: str,
                     distance_nm: float, assumptions: EconomicsAssumptions = EconomicsAssumptions(),
                     forecast_direction: str = "NEUTRAL", forecast_risk_score: float = 0.0,
                     reposition_distance_nm: float = 0.0, waiting_days: Optional[float] = None,
                     freight_rate_override_usd_t: Optional[float] = None) -> dict:
    origin, destination, cargo_tonnes, _ = _validate_route_inputs(origin, destination, cargo_tonnes)
    assumptions = assumptions.validate()
    distance_nm = _validate_distance(distance_nm)
    if vessel_class not in VESSEL_SPECS:
        raise ValueError(f"Unknown vessel class {vessel_class}")
    risk_score = _finite(forecast_risk_score, "forecast_risk_score")
    if not 0 <= risk_score <= 100:
        raise ValueError("forecast_risk_score must be between 0 and 100")
    s = VESSEL_SPECS[vessel_class]
    if cargo_tonnes < 0.40*s["dwt_min"] or cargo_tonnes > s["dwt_max"]:
        raise ValueError("Cargo is outside the configured workable vessel range")
    reposition = _finite(reposition_distance_nm, "reposition_distance_nm")
    if reposition < 0:
        raise ValueError("reposition_distance_nm cannot be negative")
    wait = assumptions.port_wait_days if waiting_days is None else _finite(waiting_days, "waiting_days")
    if wait < 0:
        raise ValueError("waiting_days cannot be negative")
    freight = assumptions.freight_rate_usd_t if freight_rate_override_usd_t is None else _finite(freight_rate_override_usd_t, "freight_rate_override_usd_t")
    if freight < 0:
        raise ValueError("freight rate cannot be negative")

    laden_days = distance_nm/(s["speed_kn"]*24)
    ballast_days = laden_days * assumptions.ballast_days_factor
    reposition_days = reposition/(s["speed_kn"]*24)
    total_days = laden_days + ballast_days + reposition_days + assumptions.loading_days + assumptions.discharge_days + assumptions.weather_contingency_days + wait
    fuel_mt = (s["laden_consumption_mt_day"]*laden_days + s["ballast_consumption_mt_day"]*ballast_days + s["ballast_consumption_mt_day"]*reposition_days)
    fuel_cost = fuel_mt*assumptions.fuel_price_usd_mt
    carbon_cost = fuel_mt*assumptions.carbon_cost_usd_t_fuel
    revenue = cargo_tonnes*freight
    opex = total_days*assumptions.daily_opex_usd
    insurance = revenue*assumptions.insurance_percent_revenue
    port_total = assumptions.port_cost_usd + assumptions.canal_cost_usd
    total_cost = fuel_cost + carbon_cost + opex + port_total + assumptions.other_voyage_cost_usd + insurance
    gross_profit = revenue-total_cost
    risk_penalty = (risk_score/100.0)*assumptions.risk_penalty_fraction*max(revenue,0)
    risk_adjusted_profit = gross_profit-risk_penalty
    return {
        "origin": origin, "destination": destination, "vessel_class": vessel_class, "cargo_tonnes": cargo_tonnes,
        "distance_nm": distance_nm, "reposition_distance_nm": reposition, "waiting_days": wait,
        "utilisation": cargo_tonnes/s["dwt_max"], "laden_days": laden_days, "ballast_days": ballast_days,
        "reposition_days": reposition_days, "voyage_days": total_days, "fuel_mt": fuel_mt,
        "fuel_cost_usd": fuel_cost, "carbon_cost_usd": carbon_cost, "revenue_usd": revenue, "opex_usd": opex,
        "insurance_usd": insurance, "port_plus_canal_usd": port_total, "other_cost_usd": assumptions.other_voyage_cost_usd,
        "total_cost_usd": total_cost, "gross_profit_usd": gross_profit, "risk_penalty_usd": risk_penalty,
        "risk_adjusted_profit_usd": risk_adjusted_profit, "profit_per_tonne_usd": risk_adjusted_profit/cargo_tonnes,
        "profit_per_day_usd": risk_adjusted_profit/total_days, "breakeven_freight_usd_t": total_cost/cargo_tonnes,
        "freight_rate_used_usd_t": freight, "forecast_direction": str(forecast_direction), "forecast_risk_score": risk_score,
    }


def optimize_vessel(origin: str, destination: str, cargo_tonnes: float, distance_nm: Optional[float],
                    assumptions: EconomicsAssumptions = EconomicsAssumptions(),
                    forecast_df: Optional[pd.DataFrame] = None,
                    require_booking_ready: bool = False,
                    cargo_type: Optional[str] = None) -> pd.DataFrame:
    assumptions = assumptions.validate()
    _, _, cargo_tonnes, cargo_type = _validate_route_inputs(origin, destination, cargo_tonnes, cargo_type)
    route_distance, route_source, route_confidence = resolve_route_distance_nm(origin, destination, distance_nm)
    if route_distance <= 0:
        raise ValueError("Main laden voyage distance must be positive")
    feas = port_feasibility(origin, destination, cargo_tonnes, cargo_type)
    rows=[]
    # Conditional candidates remain visible for decision support. Booking-ready mode
    # still applies the stricter BOOKING_READY requirement below.
    candidate_rows = feas[feas.status.isin(["FEASIBLE", "CONDITIONAL"])].copy()
    for _, r in candidate_rows.iterrows():
        code = r.vessel_class
        fcode = FORECAST_INDEX_MAP.get(code, code)
        direction, risk = "NEUTRAL", 0.0
        if forecast_df is not None and not forecast_df.empty and "vessel" in forecast_df:
            fr = forecast_df[forecast_df["vessel"] == fcode]
            if not fr.empty:
                direction = str(fr.iloc[0].get("direction", "NEUTRAL"))
                vals = [_finite(fr.iloc[0].get(k, np.nan), k) for k in ("P10", "P50", "P90")]
                p10, p50, p90 = vals
                if p10 > 0 and p50 > 0 and p90 > 0:
                    risk = float(max(0, min(100, (p90-p10)/p50*100)))
        if require_booking_ready and r.booking_status != "BOOKING_READY":
            continue
        eco = voyage_economics(origin, destination, cargo_tonnes, code, route_distance, assumptions, direction, risk)
        eco.update({
            # NOTE: use r["name"], never r.name -- r.name is the reserved pandas
            # Series attribute holding the row index, not the "name" column value.
            "vessel_name": r["name"],
            "port_status": r.status, "geometry_status": r.geometry_status, "evidence_status": r.evidence_status,
            "booking_status": r.booking_status, "data_confidence": r.data_confidence,
            "port_advisories": r.advisories, "cargo_type": cargo_type or "UNKNOWN",
            "distance_source": route_source, "distance_confidence": route_confidence,
            "recommendation_score": eco["risk_adjusted_profit_usd"],
        })
        rows.append(eco)
    if not rows:
        empty = pd.DataFrame(columns=["vessel_class","vessel_name","port_status","booking_status","risk_adjusted_profit_usd","profit_per_tonne_usd","profit_per_day_usd","selection_note"])
        if require_booking_ready:
            empty.attrs["selection_note"] = "No booking-ready port profile exists for this route; operator/terminal review is still required."
        else:
            empty.attrs["selection_note"] = "No feasible or conditional vessel candidate satisfies the current vessel/cargo/port constraints."
        return empty
    return pd.DataFrame(rows).sort_values(["recommendation_score", "profit_per_day_usd"], ascending=False).reset_index(drop=True)


def expected_index_level(current_level: float, predicted_log_return: float) -> float:
    """Convert a predicted log return into the implied future index level.

    v7 predicts a log return, not an absolute level or dollar freight rate. This
    helper is the only supported conversion boundary for downstream display.
    """
    current = _finite(current_level, "current_level")
    ret = _finite(predicted_log_return, "predicted_log_return")
    if current <= 0:
        raise ValueError("current_level must be positive")
    return float(current * math.exp(ret))


def timing_score(expected_return: float, half_width: float, recent_vol: float, risk_aversion: float = 1.0) -> float:
    er = _finite(expected_return, "expected_return")
    hw = _finite(half_width, "half_width")
    rv = _finite(recent_vol, "recent_vol")
    ra = _finite(risk_aversion, "risk_aversion")
    if hw < 0 or rv < 0 or ra < 0:
        raise ValueError("half_width, recent_vol and risk_aversion cannot be negative")
    return float(er - ra*(0.5*hw + 0.25*rv))


def market_entry_scanner(horizon_forecasts: pd.DataFrame, current_levels: dict,
                         recent_volatility: Optional[dict] = None, risk_aversion: float = 1.0) -> pd.DataFrame:
    required={"horizon_sessions","vessel","expected_return","half_width"}
    missing=required-set(horizon_forecasts.columns)
    if missing: raise ValueError(f"Missing scanner columns: {sorted(missing)}")
    recent_volatility = recent_volatility or {}
    rows=[]
    seen=set()
    for _, r in horizon_forecasts.iterrows():
        h_float = _finite(r.horizon_sessions, "horizon_sessions")
        if not h_float.is_integer(): raise ValueError("horizon_sessions must be an integer")
        h = int(h_float)
        if h <= 0: raise ValueError("horizon_sessions must be positive")
        key=(str(r.vessel),h)
        if key in seen: raise ValueError(f"duplicate forecast horizon row: {key}")
        seen.add(key)
        vol = _finite(recent_volatility.get(r.vessel,0.0), f"recent_volatility[{r.vessel}]")
        score=timing_score(r.expected_return,r.half_width,vol,risk_aversion)
        lvl=current_levels.get(r.vessel)
        p50=expected_index_level(lvl, r.expected_return) if lvl is not None else np.nan
        rows.append({**r.to_dict(),"recent_volatility":vol,"timing_score":score,"expected_level_P50":p50,
                     "prediction_unit":"log_return","expected_level_formula":"current_index * exp(predicted_log_return)",
                     "signal":"ENTER" if score>0.02 else "WAIT" if score<-0.02 else "HOLD"})
    return pd.DataFrame(rows).sort_values(["timing_score","horizon_sessions"],ascending=[False,True]).reset_index(drop=True)


def scenario_risk(point_return: float, half_width: float, recent_volatility: float,
                  vessel_class: str) -> dict:
    point_return = _finite(point_return, "point_return"); half_width = _finite(half_width, "half_width"); recent_volatility = _finite(recent_volatility, "recent_volatility")
    if half_width < 0 or recent_volatility < 0:
        raise ValueError("half_width and recent_volatility cannot be negative")
    if abs(point_return) > 5 or half_width > 5 or recent_volatility > 5:
        raise ValueError("scenario return/uncertainty inputs are implausibly large")
    return {
        "vessel_class": vessel_class,
        "bear_return": point_return-half_width,
        "base_return": point_return,
        "bull_return": point_return+half_width,
        "recent_volatility": recent_volatility,
        "scenario_note":"Bull/base/bear are deterministic stress cases around the forecast band; they are not probability estimates.",
        "mitigations":[
            "Reduce exposure or delay if downside case breaches charter margin.",
            "Prefer the vessel/route with the highest risk-adjusted voyage profit among feasible alternatives.",
            "Use optionality in laycan / cargo matching when timing score is weak.",
        ]
    }


def risk_scenario_economics(origin: str, destination: str, cargo_tonnes: float, vessel_class: str,
                            distance_nm: float, assumptions: EconomicsAssumptions,
                            point_return: float, half_width: float, recent_volatility: float,
                            base_risk_score: float = 0.0) -> dict:
    """Stress voyage economics using a clearly labelled BDI-linked freight proxy.

    This is NOT a learned route-freight model.  The scenario return scales the base
    freight assumption by exp(beta * scenario_return), where beta is configurable.
    """
    assumptions = assumptions.validate()
    base = scenario_risk(point_return, half_width, recent_volatility, vessel_class)
    scenarios = {}
    base_freight = assumptions.freight_rate_usd_t
    beta = assumptions.bdi_freight_proxy_beta
    for name, ret in (("bear", base["bear_return"]), ("base", base["base_return"]), ("bull", base["bull_return"])):
        multiplier = math.exp(beta * ret)
        stressed_freight = base_freight * multiplier
        e = voyage_economics(origin, destination, cargo_tonnes, vessel_class, distance_nm, assumptions,
                             forecast_direction=name.upper(), forecast_risk_score=base_risk_score,
                             freight_rate_override_usd_t=stressed_freight)
        e.update({"scenario": name, "scenario_return": ret, "freight_multiplier": multiplier})
        scenarios[name] = e
    base["voyage_economics"] = scenarios
    base["proxy_note"] = "Scenario freight is a configurable BDI-linked stress proxy, not a route-specific freight forecast."
    base["proxy_beta"] = float(beta)
    base["is_probability_model"] = False
    base["stress_method"] = "base_freight * exp(proxy_beta * scenario_return)"
    return base


def _as_bool(v: object, name: str) -> bool:
    if isinstance(v, bool): return v
    if pd.isna(v): return False
    s=str(v).strip().lower()
    if s in {"1","true","yes","y"}: return True
    if s in {"0","false","no","n"}: return False
    raise ValueError(f"{name} must be boolean")


def _parse_date(v: object, name: str) -> pd.Timestamp:
    t=pd.Timestamp(v)
    if pd.isna(t): raise ValueError(f"{name} must be a valid date")
    return t



def _validate_unique_ids(values: pd.Series, name: str) -> None:
    cleaned = values.astype(str).str.strip()
    if cleaned.isin({"", "nan", "None"}).any():
        raise ValueError(f"{name} contains blank IDs")
    if cleaned.duplicated().any():
        dupes = cleaned[cleaned.duplicated()].unique().tolist()[:5]
        raise ValueError(f"{name} contains duplicate IDs: {dupes}")


def _validate_idle_tables(vessels: pd.DataFrame, cargoes: pd.DataFrame) -> None:
    reqv={"vessel_id","vessel_class","available_date","position_port"}
    reqc={"cargo_id","cargo_tonnes","origin","destination","laycan_start"}
    if not reqv.issubset(vessels.columns) or not reqc.issubset(cargoes.columns):
        raise ValueError(f"Missing required vessel/cargo columns; vessel needs {sorted(reqv)}, cargo needs {sorted(reqc)}")
    _validate_unique_ids(vessels["vessel_id"], "vessel_id")
    _validate_unique_ids(cargoes["cargo_id"], "cargo_id")
    for idx,row in vessels.iterrows():
        cls=str(row["vessel_class"]).strip()
        if cls not in VESSEL_SPECS:
            raise ValueError(f"Unknown vessel_class at vessel row {idx}: {cls!r}")
        position=str(row["position_port"]).strip()
        if position not in PORTS:
            raise ValueError(f"Unknown position_port at vessel row {idx}: {position!r}")
        _parse_date(row["available_date"], f"available_date[{idx}]")
        if "position_to_origin_nm" in vessels.columns and pd.notna(row.get("position_to_origin_nm")):
            x=_finite(row.get("position_to_origin_nm"), f"position_to_origin_nm[{idx}]")
            if x < 0:
                raise ValueError(f"position_to_origin_nm[{idx}] cannot be negative")
    for idx,row in cargoes.iterrows():
        cargo=_finite(row["cargo_tonnes"], f"cargo_tonnes[{idx}]")
        if cargo <= 0:
            raise ValueError(f"cargo_tonnes[{idx}] must be positive")
        for field in ("origin","destination"):
            port=str(row[field]).strip()
            if port not in PORTS:
                raise ValueError(f"Unknown {field} at cargo row {idx}: {port!r}")
        start=_parse_date(row["laycan_start"], f"laycan_start[{idx}]")
        if "laycan_end" in cargoes.columns and pd.notna(row.get("laycan_end")):
            end=_parse_date(row.get("laycan_end"), f"laycan_end[{idx}]")
            if end < start:
                raise ValueError(f"laycan_end[{idx}] cannot precede laycan_start[{idx}]")
        if "distance_nm" in cargoes.columns and pd.notna(row.get("distance_nm")):
            _validate_distance(row.get("distance_nm"), f"distance_nm[{idx}]")

def match_idle_vessels(vessels: pd.DataFrame, cargoes: pd.DataFrame,
                       assumptions: EconomicsAssumptions = EconomicsAssumptions(),
                       require_booking_ready: bool = False,
                       allow_unprofitable: bool = False) -> pd.DataFrame:
    """Match idle vessels to cargo using economic score and schedule feasibility."""
    assumptions = assumptions.validate()
    _validate_idle_tables(vessels, cargoes)
    pairs=[]
    for _,v in vessels.iterrows():
        cls=str(v.vessel_class).strip()
        available=_parse_date(v.available_date,"available_date")
        position=str(v.position_port).strip()
        for _,c in cargoes.iterrows():
            cargo=float(_finite(c.cargo_tonnes,"cargo_tonnes"))
            if not (0.4*VESSEL_SPECS[cls]["dwt_min"] <= cargo <= VESSEL_SPECS[cls]["dwt_max"]):
                continue
            cargo_type = c.get("cargo_type") if "cargo_type" in cargoes.columns else None
            p=port_feasibility(str(c.origin),str(c.destination),cargo,cargo_type)
            fr=p[p.vessel_class==cls]
            if fr.empty or fr.iloc[0].status not in {"FEASIBLE", "CONDITIONAL"}:
                continue
            if require_booking_ready and fr.iloc[0].booking_status != "BOOKING_READY":
                continue
            start=_parse_date(c.laycan_start,"laycan_start")
            end=_parse_date(c.laycan_end,"laycan_end") if "laycan_end" in cargoes.columns and pd.notna(c.get("laycan_end")) else None
            raw_override=v.get("position_to_origin_nm")
            if raw_override is not None and not pd.isna(raw_override):
                override_value = _finite(raw_override, "position_to_origin_nm")
                if override_value < 0:
                    raise ValueError("position_to_origin_nm cannot be negative")
                reposition=override_value
                distance_source="explicit_override"
            elif position == str(c.origin):
                reposition=0.0; distance_source="same_port"
            else:
                reposition, distance_source, _ = resolve_route_distance_nm(position,str(c.origin),None)
            speed=VESSEL_SPECS[cls]["speed_kn"]
            reposition_days=reposition/(speed*24)
            arrival=available+pd.to_timedelta(reposition_days,unit="D")
            wait=max(0.0,(start-arrival).total_seconds()/86400)
            if end is not None and arrival > end: continue
            cargo_distance = c.get("distance_nm") if "distance_nm" in cargoes.columns and pd.notna(c.get("distance_nm")) else None
            route_distance, route_source, route_conf = resolve_route_distance_nm(str(c.origin),str(c.destination),cargo_distance)
            if route_distance <= 0: continue
            eco=voyage_economics(str(c.origin),str(c.destination),cargo,cls,route_distance,assumptions,reposition_distance_nm=reposition,waiting_days=wait)
            score=eco["risk_adjusted_profit_usd"]
            if (not allow_unprofitable) and score <= 0:
                continue
            pairs.append({"vessel_id":v.vessel_id,"cargo_id":c.cargo_id,"vessel_name":fr.iloc[0]["name"],"position_port":position,
                          "arrival_at_origin":arrival,"wait_days":wait,"reposition_distance_nm":reposition,
                          "reposition_distance_source":distance_source,"route_distance_source":route_source,
                          "route_distance_confidence":route_conf,"cargo_type":cargo_type or "UNKNOWN",
                          **eco,"match_score":score,"port_status":fr.iloc[0].status,
                          "booking_status":fr.iloc[0].booking_status,"data_confidence":fr.iloc[0].data_confidence})
    if not pairs: return pd.DataFrame()
    out=pd.DataFrame(pairs).sort_values("match_score",ascending=False)
    vessel_ids=list(vessels.vessel_id); cargo_ids=list(cargoes.cargo_id)
    vi={x:i for i,x in enumerate(vessel_ids)}; ci={x:i for i,x in enumerate(cargo_ids)}
    W=np.full((len(vessel_ids),len(cargo_ids)),-1e18,dtype=float)
    for _,r in out.iterrows(): W[vi[r.vessel_id],ci[r.cargo_id]]=float(r.match_score)
    selected=[]
    try:
        from scipy.optimize import linear_sum_assignment
        rr,cc=linear_sum_assignment(-W)
        for i,j in zip(rr,cc):
            if W[i,j] <= -1e17: continue
            hit=out[(out.vessel_id==vessel_ids[i])&(out.cargo_id==cargo_ids[j])]
            if not hit.empty: selected.append(hit.iloc[0].to_dict())
        if selected: return pd.DataFrame(selected).sort_values("match_score",ascending=False).reset_index(drop=True)
    except ImportError:
        # SciPy is optional; use deterministic greedy fallback when unavailable.
        pass
    selected=[]; used_v=set(); used_c=set()
    for _,r in out.iterrows():
        if r.vessel_id in used_v or r.cargo_id in used_c: continue
        selected.append(r.to_dict()); used_v.add(r.vessel_id); used_c.add(r.cargo_id)
    return pd.DataFrame(selected).sort_values("match_score",ascending=False).reset_index(drop=True)


def save_config(path: str | Path, assumptions: EconomicsAssumptions):
    assumptions.validate()
    Path(path).write_text(json.dumps(asdict(assumptions),indent=2), encoding="utf-8")


if __name__ == "__main__":
    print(port_feasibility("Newcastle", "Paradip", 150000).to_string(index=False))
