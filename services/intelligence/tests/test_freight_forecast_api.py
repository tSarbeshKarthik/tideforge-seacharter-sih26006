"""API tests for honest target-blocked freight forecasting behavior."""

from __future__ import annotations

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _request() -> dict[str, object]:
    return {
        "dataset_id": "BDI-PI",
        "model_id": "lightgbm",
        "target_series_id": "PI",
        "target_measure": "MARKET_INDEX",
        "target_unit": "INDEX_POINTS",
        "route_id": None,
        "vessel_class": "PANAMAX",
        "as_of": "2026-09-05T00:00:00Z",
        "horizon_observations": 14,
    }


def test_forecast_api_reports_target_data_block_without_fake_values() -> None:
    response = client.post("/v1/freight/forecast", json=_request())
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "TARGET_DATA_BLOCKED"
    assert payload["distribution"] is None
    assert payload["point_forecast"] is None
    assert payload["dataset_version"] is None
    assert payload["model_version"] is None
    assert payload["training_cutoff"] is None
    assert payload["promotion_status"] == "INSUFFICIENT_EVIDENCE"
    assert payload["calibration_status"] == "NOT_ASSESSED"
    assert payload["integration_signal"] == "FREIGHT_MARKET_REGIME_SIGNAL"
    assert payload["route_rate_conversion_permitted"] is False


def test_market_index_api_rejects_route_rate_semantics() -> None:
    request = _request()
    request["route_id"] = "DBCT-PARADIP"
    response = client.post("/v1/freight/forecast", json=request)
    assert response.status_code == 422
    assert "not a geographic route freight rate" in response.text


def test_pi_api_rejects_non_panamax_vessel_identity_and_naive_timestamp() -> None:
    wrong_vessel = _request()
    wrong_vessel["vessel_class"] = "CAPESIZE"
    assert client.post("/v1/freight/forecast", json=wrong_vessel).status_code == 422
    naive = _request()
    naive["as_of"] = "2026-09-05T00:00:00"
    assert client.post("/v1/freight/forecast", json=naive).status_code == 422
