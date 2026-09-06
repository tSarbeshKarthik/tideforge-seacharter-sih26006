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


def test_unknown_forecast_identity_fails_closed_without_fake_values() -> None:
    response = client.post("/v1/freight/forecast", json=_request())
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "MODEL_ARTIFACT_MISSING"
    assert payload["distribution"] is None
    assert payload["point_forecast"] is None
    assert payload["dataset_version"] is None
    assert payload["model_version"] is None
    assert payload["training_cutoff"] is None
    assert payload["promotion_status"] == "INSUFFICIENT_EVIDENCE"
    assert payload["calibration_status"] == "NOT_ASSESSED"
    assert payload["integration_signal"] == "FREIGHT_MARKET_REGIME_SIGNAL"
    assert payload["route_rate_conversion_permitted"] is False


def test_installed_research_api_returns_index_quantiles_with_provenance() -> None:
    request = _request()
    request.update(
        {
            "dataset_id": "MENDELEY-T76CKH2YGG-V1-PI",
            "model_id": "gradient-boosting-panamax-pi-h14",
            "as_of": "2019-07-11T00:00:00Z",
        }
    )
    response = client.post("/v1/freight/forecast", json=request)
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "AVAILABLE"
    assert payload["promotion_status"] == "BASELINE_WINNER"
    assert payload["target_use_status"] == "RESEARCH_EVALUATION_ONLY"
    assert payload["dataset_source_reference"] == "https://doi.org/10.17632/t76ckh2ygg.1"
    assert payload["licence_class"] == "CC-BY-4.0"
    assert payload["distribution"]["unit"] == "INDEX_POINTS"
    quantiles = [
        payload["distribution"][key] for key in ("p10", "p25", "p50", "p75", "p90")
    ]
    assert quantiles == sorted(quantiles)
    assert payload["target_timestamp"] == "2019-07-31T00:00:00Z"
    assert payload["current_index_points"] == 1881.0
    assert payload["route_rate_conversion_permitted"] is False
    assert "USD/MT" in " ".join(payload["source_limitations"])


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
