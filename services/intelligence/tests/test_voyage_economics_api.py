"""Phase D1 voyage-economics API integration tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from main import app
from tests.test_voyage_economics import complete_request


def test_voyage_economics_api_returns_transparent_complete_result() -> None:
    response = TestClient(app).post(
        "/v1/voyage/economics",
        json=complete_request().model_dump(mode="json"),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["completeness_status"] == "COMPLETE"
    assert payload["cost_semantic"] == "IMPLIED_VOYAGE_ECONOMIC_COST"
    assert payload["market_freight_rate"] is None
    assert payload["timeline"]["laden_sea_days"] == "10"
    assert payload["cost_lines"]


def test_voyage_economics_api_rejects_unlabelled_extra_input() -> None:
    payload = complete_request().model_dump(mode="json")
    payload["invented_market_rate"] = 42
    response = TestClient(app).post("/v1/voyage/economics", json=payload)
    assert response.status_code == 422


def test_voyage_economics_api_preserves_rejected_feasibility() -> None:
    payload = complete_request().model_dump(mode="json")
    payload["feasibility_assessments"][0]["status"] = "REJECTED"
    payload["feasibility_assessments"][0]["notes"] = ["Synthetic rejection."]
    response = TestClient(app).post("/v1/voyage/economics", json=payload)
    assert response.status_code == 200
    result = response.json()
    assert result["feasibility_status"] == "REJECTED"
    assert result["completeness_status"] == "UNRESOLVED"
    assert result["total_voyage_cost"] is None
    assert result["executable"] is False
