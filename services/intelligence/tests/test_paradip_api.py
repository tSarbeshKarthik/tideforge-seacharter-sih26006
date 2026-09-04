"""API integration tests for the Phase B1 Paradip reference and feasibility routes."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def valid_payload() -> dict[str, object]:
    return {
        "vessel": {
            "name": "MV API Contract Test",
            "size_class": "CAPESIZE",
            "loa_metres": 299,
            "beam_metres": 45,
            "draft_laden_metres": 15,
        },
        "commodity": "COKING_COAL",
        "berth_id": "PPA-BERTH-03",
    }


class TestParadipReferenceApi:
    def test_get_returns_installed_snapshot(self, client: TestClient) -> None:
        response = client.get("/v1/ports/paradip/berths")
        assert response.status_code == 200
        payload = response.json()
        assert payload["record_count"] == len(payload["berths"]) == 24
        assert payload["source"]["provenance"]["quality_class"] == "AUTHORITATIVE"

    def test_get_contains_berth_03(self, client: TestClient) -> None:
        payload = client.get("/v1/ports/paradip/berths").json()
        berth = next(item for item in payload["berths"] if item["berth_id"] == "PPA-BERTH-03")
        assert berth["canonical_name"] == "New Coal Import Berth"
        assert berth["conditions"][0]["code"] == "HIGH_TIDE_BERTHING"


class TestVesselBerthApi:
    def test_post_returns_explained_feasible_result(self, client: TestClient) -> None:
        response = client.post("/v1/feasibility/vessel-berth", json=valid_payload())
        assert response.status_code == 200
        payload = response.json()
        assert payload["overall_status"] == "FEASIBLE"
        assert len(payload["checks"]) == 4
        assert len(payload["reasons"]) == 4

    def test_post_returns_high_tide_condition(self, client: TestClient) -> None:
        payload = valid_payload()
        payload["vessel"]["draft_laden_metres"] = 16  # type: ignore[index]
        response = client.post("/v1/feasibility/vessel-berth", json=payload)
        assert response.status_code == 200
        result = response.json()
        assert result["overall_status"] == "CONDITIONAL"
        assert result["conditions"][0]["code"] == "HIGH_TIDE_BERTHING"

    def test_invalid_vessel_payload_returns_422(self, client: TestClient) -> None:
        payload = valid_payload()
        payload["vessel"] = {"name": "Missing class"}
        assert client.post("/v1/feasibility/vessel-berth", json=payload).status_code == 422

    def test_extra_payload_field_returns_422(self, client: TestClient) -> None:
        payload = valid_payload()
        payload["local_snapshot_path"] = "C:/arbitrary.json"
        assert client.post("/v1/feasibility/vessel-berth", json=payload).status_code == 422

    def test_unknown_berth_returns_404(self, client: TestClient) -> None:
        payload = valid_payload()
        payload["berth_id"] = "PPA-BERTH-99"
        response = client.post("/v1/feasibility/vessel-berth", json=payload)
        assert response.status_code == 404
        assert "Unknown berth" in response.json()["detail"]
