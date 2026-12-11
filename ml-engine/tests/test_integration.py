import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

import seacharter_decision_engine as de
import sea_charter_integration as integration
from seacharter_decision_engine import (
    EconomicsAssumptions, PORTS, port_feasibility, port_distance_nm,
    resolve_route_distance_nm, voyage_economics, risk_scenario_economics,
)


def _mock_forecast():
    return pd.DataFrame([
        {"vessel": v, "horizon_sessions": 10, "expected_return": np.log(3030.0/3000.0), "return_point": np.log(3030.0/3000.0),
         "current_index": 3000.0, "P10": 2850.0, "P50": 3030.0, "P90": 3220.0,
         "direction": "UP"}
        for v in ["HSI", "SI", "PI", "CI"]
    ])


def _minimal_bdi(tmp_path):
    (tmp_path / "BDI_data.csv").write_text(
        "Date,HSI,SI,PI,CI,DTI\n2026-09-01,1000,1500,2000,3000,1200\n"
        "2026-09-02,1010,1510,2010,3010,1210\n2026-09-03,1020,1525,2025,3030,1220\n"
    )


def test_integrated_snapshot(monkeypatch, tmp_path):
    _minimal_bdi(tmp_path)
    monkeypatch.setattr(integration, "forecast_latest", lambda *_args: _mock_forecast())
    monkeypatch.setattr(integration, "load_current_context", lambda *_args: {"status": "ok", "sources": {}})
    r = integration.sea_charter_decision(tmp_path, "unused.joblib", "Nacala", "Paradip", 40000, 4200,
        assumptions=EconomicsAssumptions(), cargo_type="thermal coal")
    assert r["schema_version"] == "sea-charter-decision-v3"
    assert len(r["forecast"]) == 4
    assert r["route"]["distance_source"] == "explicit_input"
    assert "route_economics" in r and "risk" in r
    assert "voyage_economics" in r["risk"]


def test_default_economics_is_package_relative_and_valid():
    a = integration.load_default_economics()
    assert isinstance(a, EconomicsAssumptions)
    a.validate()


def test_idle_optional(monkeypatch, tmp_path):
    _minimal_bdi(tmp_path)
    monkeypatch.setattr(integration, "forecast_latest", lambda *_args: _mock_forecast())
    monkeypatch.setattr(integration, "load_current_context", lambda *_args: {"status": "ok", "sources": {}})
    vessels = pd.DataFrame([{"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-06","position_port":"Nacala"}])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","distance_nm":4200,"laycan_start":"2026-09-08","cargo_type":"thermal coal"}])
    r = integration.sea_charter_decision(tmp_path, "unused.joblib", "Nacala", "Paradip", 40000, 4200,
        idle_vessels=vessels, cargo_book=cargo, cargo_type="thermal coal")
    assert "idle_matches" in r


def test_configured_route_table_has_real_demo_entries_and_metadata_is_not_a_route_entry():
    import seacharter_decision_engine as de
    routes = de._route_entries()
    assert len(routes) >= 10
    assert "distance_nm" in routes["Newcastle -> Paradip"]
    import seacharter_decision_engine as de
    assert "_schema" not in routes
    d, src, conf = de.resolve_route_distance_nm("Newcastle", "Paradip")
    assert d == routes["Newcastle -> Paradip"]["distance_nm"]
    assert src == "configured_route_table"
    assert conf == "planning_only"


def test_port_config_is_single_source_of_truth():
    import seacharter_decision_engine as de
    configured = json.loads(de.PORT_CONFIG_PATH.read_text(encoding="utf-8"))
    assert de.PORTS == configured
    assert not hasattr(de, "HARD_FEASIBLE_REVIEW")


def test_unknown_port_limits_are_conditional_not_feasible():
    r = port_feasibility("Hay Point (DBCT Berth 1)", "Paradip", 40000, cargo_type="thermal coal")
    row = r[r.vessel_class == "SI"].iloc[0]
    assert row.status == "CONDITIONAL"
    assert row.booking_status == "TERMINAL_VETTING_REQUIRED"


def test_cargo_type_mismatch_is_infeasible():
    r = port_feasibility("Paradip Berth 05 (Coal Berth 01)", "Paradip", 40000, cargo_type="coking coal")
    assert all(r.status == "INFEASIBLE")
    assert any("incompatible" in x for x in r.reasons)


def test_unknown_cargo_type_on_specialized_berth_is_conditional():
    r = port_feasibility("Paradip Berth 05 (Coal Berth 01)", "Paradip", 40000)
    row = r[r.vessel_class == "SI"].iloc[0]
    assert row.status == "CONDITIONAL"
    assert "cargo_type confirmation" in row.advisories


def test_idle_match_includes_repositioning_once():
    import seacharter_decision_engine as de
    a = de.EconomicsAssumptions(freight_rate_usd_t=100.0, port_cost_usd=0.0, other_voyage_cost_usd=0.0, daily_opex_usd=1000.0)
    vessels = pd.DataFrame([{"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-01","position_port":"Newcastle"}])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","distance_nm":4200,"laycan_start":"2026-10-01","cargo_type":"thermal coal"}])
    r = de.match_idle_vessels(vessels, cargo, a)
    assert len(r) == 1
    row = r.iloc[0]
    assert abs(float(row.match_score) - float(row.risk_adjusted_profit_usd)) < 1e-9
    assert float(row.reposition_distance_nm) > 0


def test_same_port_reposition_is_zero():
    import seacharter_decision_engine as de
    a = de.EconomicsAssumptions(freight_rate_usd_t=100.0, port_cost_usd=0.0, other_voyage_cost_usd=0.0)
    vessels = pd.DataFrame([{"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-01","position_port":"Nacala"}])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","distance_nm":4200,"laycan_start":"2026-09-02","cargo_type":"thermal coal"}])
    r = de.match_idle_vessels(vessels, cargo, a)
    assert len(r) == 1
    assert float(r.iloc[0].reposition_distance_nm) == 0.0
    assert r.iloc[0].reposition_distance_source == "same_port"


def test_unprofitable_idle_pairs_are_not_assigned_by_default():
    import seacharter_decision_engine as de
    a = de.EconomicsAssumptions(freight_rate_usd_t=1.0, port_cost_usd=0.0, other_voyage_cost_usd=0.0)
    vessels = pd.DataFrame([{"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-01","position_port":"Nacala"}])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","distance_nm":4200,"laycan_start":"2026-09-02","cargo_type":"thermal coal"}])
    assert de.match_idle_vessels(vessels, cargo, a).empty
    assert len(de.match_idle_vessels(vessels, cargo, a, allow_unprofitable=True)) == 1



def test_idle_cargo_can_omit_distance_and_use_route_resolver():
    import seacharter_decision_engine as de
    a = de.EconomicsAssumptions(freight_rate_usd_t=100.0, port_cost_usd=0.0, other_voyage_cost_usd=0.0)
    vessels = pd.DataFrame([{"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-01","position_port":"Nacala"}])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","laycan_start":"2026-09-02","cargo_type":"thermal coal"}])
    r = de.match_idle_vessels(vessels, cargo, a)
    assert len(r) == 1
    assert r.iloc[0].route_distance_source == "configured_route_table"


def test_route_distance_provenance_and_fallback():
    d, src, conf = resolve_route_distance_nm("Newcastle", "Nacala")
    assert d > 0 and src == "configured_route_table" and conf == "planning_only"
    assert np.isclose(d, 5942.919)
    d2 = port_distance_nm("Newcastle", "Nacala")
    assert np.isclose(d, d2)


def test_unknown_route_still_uses_explicit_planning_fallback():
    d, src, conf = resolve_route_distance_nm("Nacala", "Beira")
    assert d > 0 and src == "great_circle_fallback" and conf == "planning_only"


def test_nan_and_negative_economics_inputs_are_rejected():
    import seacharter_decision_engine as de
    import pytest
    with pytest.raises(ValueError):
        de.voyage_economics("Nacala", "Paradip", float("nan"), "PI", 4200)
    with pytest.raises(ValueError):
        de.voyage_economics("Nacala", "Paradip", 40000, "PI", float("nan"))
    with pytest.raises(ValueError):
        de.EconomicsAssumptions(fuel_price_usd_mt=-1).validate()


def test_risk_scenario_changes_economics_and_stays_explicitly_proxy():
    a = EconomicsAssumptions(freight_rate_usd_t=30.0, port_cost_usd=0, other_voyage_cost_usd=0)
    r = risk_scenario_economics("Nacala", "Paradip", 40000, "PI", 4200, a, 0.05, 0.03, 0.02)
    assert "voyage_economics" in r
    assert r["voyage_economics"]["bear"]["revenue_usd"] < r["voyage_economics"]["bull"]["revenue_usd"]
    assert "proxy" in r["proxy_note"].lower()


def test_negative_position_override_is_rejected():
    import seacharter_decision_engine as de
    vessels = pd.DataFrame([{"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-01","position_port":"Nacala","position_to_origin_nm":-1}])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","distance_nm":4200,"laycan_start":"2026-09-02","cargo_type":"thermal coal"}])
    import pytest
    with pytest.raises(ValueError):
        de.match_idle_vessels(vessels, cargo, de.EconomicsAssumptions(freight_rate_usd_t=100, port_cost_usd=0, other_voyage_cost_usd=0))


def test_nonfinite_route_distance_is_rejected():
    import pytest
    with pytest.raises(ValueError):
        resolve_route_distance_nm("Nacala", "Paradip", float("inf"))


def test_indicative_geometry_failures_are_conditional_not_hard_infeasible():
    import seacharter_decision_engine as de
    r = de.port_feasibility("Baltimore", "Paradip", 40000, cargo_type="thermal coal")
    si = r[r.vessel_class == "SI"].iloc[0]
    assert si.status == "CONDITIONAL"
    assert si.geometry_status == "UNKNOWN"
    assert "non-verified" in si.advisories


def test_booking_ready_requires_explicit_config_flag():
    import seacharter_decision_engine as de
    r = de.optimize_vessel("Nacala", "Paradip", 40000, None, de.EconomicsAssumptions(), cargo_type="thermal coal", require_booking_ready=True)
    assert r.empty
    assert "No booking-ready" in r.attrs.get("selection_note", "")


def test_idle_input_validation_is_not_silent():
    import seacharter_decision_engine as de
    import pytest
    vessels = pd.DataFrame([{"vessel_id":"V1","vessel_class":"NOT_A_CLASS","available_date":"2026-09-01","position_port":"Nacala"}])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","laycan_start":"2026-09-02"}])
    with pytest.raises(ValueError, match="Unknown vessel_class"):
        de.match_idle_vessels(vessels, cargo)


def test_idle_duplicate_ids_are_rejected():
    import seacharter_decision_engine as de
    import pytest
    vessels = pd.DataFrame([
        {"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-01","position_port":"Nacala"},
        {"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-02","position_port":"Nacala"},
    ])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","laycan_start":"2026-09-02"}])
    with pytest.raises(ValueError, match="duplicate IDs"):
        de.match_idle_vessels(vessels, cargo)


def test_laycan_end_before_start_is_rejected():
    import seacharter_decision_engine as de
    import pytest
    vessels = pd.DataFrame([{"vessel_id":"V1","vessel_class":"PI","available_date":"2026-09-01","position_port":"Nacala"}])
    cargo = pd.DataFrame([{"cargo_id":"C1","cargo_tonnes":40000,"origin":"Nacala","destination":"Paradip","laycan_start":"2026-09-08","laycan_end":"2026-09-07"}])
    with pytest.raises(ValueError, match="laycan_end"):
        de.match_idle_vessels(vessels, cargo)


def test_risk_proxy_metadata_is_explicit():
    import seacharter_decision_engine as de
    a = de.EconomicsAssumptions()
    r = de.risk_scenario_economics("Nacala", "Paradip", 40000, "PI", 3428.11, a, 0.03, 0.02, 0.01)
    assert r["is_probability_model"] is False
    assert r["proxy_beta"] == a.bdi_freight_proxy_beta


def test_unknown_economic_keys_are_rejected():
    import pytest
    with pytest.raises(ValueError, match="Unknown economics"):
        EconomicsAssumptions.from_mapping({"freight_rate_usd_t":25,"freight_rate_usd_typo":26})


def test_boolean_numeric_inputs_are_rejected():
    import seacharter_decision_engine as de
    import pytest
    with pytest.raises(ValueError, match="not boolean"):
        de.voyage_economics("Nacala","Paradip",40000,"PI",True)


def test_forecast_validation_rejects_nonmonotone_band(monkeypatch):
    import pytest
    bad=_mock_forecast().copy()
    bad.loc[0,"P10"]=3100.0
    monkeypatch.setattr(integration, "forecast_latest", lambda *_args: bad)
    with pytest.raises(ValueError, match="not monotone"):
        integration._validate_forecast_frame(bad)


def test_scanner_rejects_duplicate_horizon():
    import seacharter_decision_engine as de
    import pytest
    df=pd.DataFrame([
        {"horizon_sessions":10,"vessel":"HSI","expected_return":0.01,"half_width":0.02},
        {"horizon_sessions":10,"vessel":"HSI","expected_return":0.02,"half_width":0.02},
    ])
    with pytest.raises(ValueError, match="duplicate forecast horizon"):
        de.market_entry_scanner(df,{"HSI":1000})


def test_scanner_rejects_fractional_horizon():
    import seacharter_decision_engine as de
    import pytest
    df=pd.DataFrame([{"horizon_sessions":10.5,"vessel":"HSI","expected_return":0.01,"half_width":0.02}])
    with pytest.raises(ValueError, match="integer"):
        de.market_entry_scanner(df,{"HSI":1000})


def test_primary_terminal_conditional_confidence_is_recognized():
    r = port_feasibility("Hay Point (DBCT Berth 1)", "Paradip", 40000, cargo_type="thermal coal")
    vals = set(r.evidence_status)
    assert "PRIMARY_CONDITIONAL" not in vals  # Paradip is the controlling lower-confidence endpoint
    dbct_only = port_feasibility("Hay Point (DBCT Berth 1)", "Hay Point (DBCT Berth 2)", 40000, cargo_type="thermal coal")
    assert set(dbct_only.evidence_status) == {"PRIMARY_CONDITIONAL"}


def test_route_config_records_require_distance_and_supported_type():
    import seacharter_decision_engine as de
    assert all("distance_nm" in v and v.get("distance_type") in {"planning_geodesic_estimate", "approved_sea_route"} for v in de._route_entries().values())


def test_economics_rejects_numeric_strings():
    import pytest
    with pytest.raises(ValueError, match="real numeric"):
        EconomicsAssumptions.from_mapping({"fuel_price_usd_mt": "550"})


def test_port_boolean_flags_are_real_booleans():
    import json, pathlib, pytest
    path = pathlib.Path(de.__file__).resolve().parent / "config" / "ports.json"
    payload = json.loads(path.read_text())
    payload["__bad__"] = {"booking_ready": "false"}
    old = de.PORTS
    try:
        de.PORTS = payload
        with pytest.raises(ValueError, match="booking_ready must be a JSON boolean"):
            de._validate_configuration()
    finally:
        de.PORTS = old
        de._validate_configuration()


def test_log_return_boundary_never_treated_as_absolute_level():
    import seacharter_decision_engine as de
    import pytest
    assert np.isclose(de.expected_index_level(100.0, 0.0), 100.0)
    assert np.isclose(de.expected_index_level(100.0, np.log(1.05)), 105.0)
    with pytest.raises(ValueError):
        de.expected_index_level(100.0, np.nan)


def test_wti_parser_tolerates_dot_holidays(tmp_path):
    import market_context
    src = tmp_path / "DCOILWTICO (1).csv"
    src.write_text("observation_date,DCOILWTICO\n2026-01-01,.\n2026-01-02,70.5\n")
    out = market_context.load_current_context(tmp_path)
    assert out["sources"]["WTI"]["value_usd_bbl"] == 70.5


def test_configurable_route_reverse_lookup_is_safe(monkeypatch):
    import seacharter_decision_engine as de
    old = de.ROUTE_DISTANCES
    try:
        de.ROUTE_DISTANCES = {"A -> B": {"distance_nm": 100.0, "symmetric": True, "source": "test", "distance_type": "planning_geodesic_estimate"}, "_schema": {}}
        old_ports = de.PORTS
        de.PORTS = {"A":{"coordinates":[0,0]}, "B":{"coordinates":[0,1]}}
        assert np.isclose(de.resolve_route_distance_nm("B","A")[0],100.0)
    finally:
        de.ROUTE_DISTANCES = old
        de.PORTS = old_ports
        de._validate_configuration()


def test_feature_engineering_is_causal_at_each_origin():
    import seacharter_v7_final as v7
    bdi, cmo, _ = v7.load_raw(ROOT / "data")
    full, features = v7.build_features(bdi, cmo, use_cmo=False, with_targets=False)
    # Compare an origin's feature vector with a build made from a dataset cut at that origin.
    target_pos = min(220, len(full) - 1)
    target_date = full.iloc[target_pos].Date
    truncated_bdi = bdi[bdi.Date <= target_date].copy()
    cut, cut_features = v7.build_features(truncated_bdi, cmo, use_cmo=False, with_targets=False)
    assert features == cut_features
    a = full[full.Date == target_date].iloc[0][features].to_numpy(float)
    b = cut[cut.Date == target_date].iloc[0][features].to_numpy(float)
    assert np.allclose(a, b, equal_nan=False)


def test_forecast_to_level_conversion_is_explicit_in_scanner():
    import seacharter_decision_engine as de
    df=pd.DataFrame([{"horizon_sessions":10,"vessel":"PI","expected_return":np.log(1.10),"half_width":0.02}])
    out=de.market_entry_scanner(df, {"PI":1000})
    assert np.isclose(float(out.iloc[0].expected_level_P50), 1100.0)
    assert out.iloc[0].prediction_unit == "log_return"


def test_end_to_end_real_artifact_schema_and_units():
    from seacharter_v7_final import forecast_latest
    artifact = ROOT / "v7_final_artifacts" / "seacharter_v7_final.joblib"
    out = forecast_latest(ROOT / "data", artifact)
    assert set(["vessel","horizon_sessions","return_point","current_index","P10","P50","P90"]).issubset(out.columns)
    for _, row in out.iterrows():
        assert int(row.horizon_sessions) == 10
        assert np.isclose(float(row.P50), float(row.current_index) * np.exp(float(row.return_point)))
        assert float(row.P10) <= float(row.P50) <= float(row.P90)



def test_cmo_parser_and_feature_builder_survive_column_shift(tmp_path):
    import shutil
    import pandas as pd
    import seacharter_v7_final as v7
    src=ROOT / "data" / "CMO-Historical-Data-Monthly.xlsx"
    raw=pd.read_excel(src, sheet_name="Monthly Prices", header=None)
    raw.insert(1, "Inserted metadata column", None)
    shifted=tmp_path / "CMO-Historical-Data-Monthly.xlsx"
    raw.to_excel(shifted, sheet_name="Monthly Prices", header=False, index=False)
    shutil.copy(ROOT / "data" / "BDI_data.csv", tmp_path / "BDI_data.csv")
    bdi,cmo,_=v7.load_raw(tmp_path)
    data,features=v7.build_features(bdi,cmo,use_cmo=True,with_targets=True)
    assert {"month","Brent","Australian_Coal","available_on"}.issubset(cmo.columns)
    assert {"brent_r1m","coal_r1m","brent_coal"}.issubset(features)
    assert not data.empty


def test_context_reports_optional_source_parse_failure(tmp_path):
    import market_context
    (tmp_path/"DCOILWTICO (1).csv").write_text("bad\nnot,a,real,file\n")
    out=market_context.load_current_context(tmp_path)
    assert out["status"] == "partial"
    assert any("WTI context unavailable" in w for w in out["warnings"])


def test_cmo_macro_ood_clipping_is_fold_safe():
    import seacharter_v7_final as v7
    b, c, _ = v7.load_raw(ROOT / "data")
    data, features = v7.build_features(b, c, use_cmo=True, with_targets=True)
    model = v7.candidate_models(use_cmo=True)["Ridge"]
    train = data.iloc[:-100]
    test = data.iloc[-10:]
    model.fit(train[features], train["y_PI"])
    preds = model.predict(test[features])
    assert np.isfinite(preds).all()
    clip = model.named_steps["macropercentileclipper"]
    for feature, (lo, hi) in clip.bounds_.items():
        assert lo <= hi
        assert np.isclose(lo, np.quantile(train[feature], 0.01))
        assert np.isclose(hi, np.quantile(train[feature], 0.99))


def test_current_context_does_not_forward_fill_external_wti(tmp_path):
    from market_context import load_wti_series
    p = tmp_path / "wti.csv"
    p.write_text("DATE,DCOILWTICO\n2026-01-01,75.0\n2026-01-02,.\n")
    df = load_wti_series(p)
    assert pd.isna(df.loc[df["Date"] == pd.Timestamp("2026-01-02"), "DCOILWTICO"]).all()


def test_default_artifact_path_matches_default_artifact_schema():
    """Guards against the class of drift a review pass once caught: a documented
    default artifact/schema pointing at a different model than the code actually
    resolves to. If DEFAULT_ARTIFACT_PATH's own artifact is present, its recorded
    schema_version must equal DEFAULT_ARTIFACT_SCHEMA."""
    import joblib
    if not integration.DEFAULT_ARTIFACT_PATH.exists():
        return
    payload = joblib.load(integration.DEFAULT_ARTIFACT_PATH)
    assert payload.get("schema_version") == integration.DEFAULT_ARTIFACT_SCHEMA
