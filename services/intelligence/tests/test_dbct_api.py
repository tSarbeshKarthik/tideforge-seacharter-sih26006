"""API tests for Phase B2 Port of Hay Point and DBCT endpoints."""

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
            "name": "Synthetic API test vessel",
            "size_class": "CAPESIZE",
            "deadweight_tonnes": 180000,
            "loa_metres": 290,
            "beam_metres": 45,
            "draft_laden_metres": 14.5,
        },
        "commodity": "COKING_COAL",
        "berth_id": "DBCT-BERTH-1",
    }


def test_get_hay_point_returns_port_identity_only(client: TestClient) -> None:
    response = client.get("/v1/ports/hay-point")
    assert response.status_code == 200
    payload = response.json()
    assert payload["port_id"] == "PORT-HAY-POINT"
    assert payload["canonical_name"] == "Port of Hay Point"
    assert "terminal_id" not in payload


def test_get_dbct_returns_terminal_snapshot_nested_in_port(client: TestClient) -> None:
    response = client.get("/v1/terminals/dbct")
    assert response.status_code == 200
    payload = response.json()
    assert payload["record_count"] == len(payload["berths"]) == 4
    assert payload["terminal"]["terminal_id"] == "DBCT"
    assert payload["terminal"]["port_id"] == payload["port"]["port_id"]


def test_post_returns_conservative_explained_result(client: TestClient) -> None:
    response = client.post("/v1/feasibility/dbct-terminal", json=valid_payload())
    assert response.status_code == 200
    payload = response.json()
    assert payload["overall_status"] == "UNKNOWN"
    assert len(payload["checks"]) == len(payload["reasons"]) == 5
    assert len(payload["conditions"]) == 2


def test_unsupported_commodity_is_rejected(client: TestClient) -> None:
    payload = valid_payload()
    payload["commodity"] = "LIMESTONE"
    response = client.post("/v1/feasibility/dbct-terminal", json=payload)
    assert response.status_code == 200
    assert response.json()["overall_status"] == "REJECTED"


def test_malformed_vessel_payload_returns_422(client: TestClient) -> None:
    payload = valid_payload()
    payload["vessel"] = {"name": "Missing class"}
    assert client.post("/v1/feasibility/dbct-terminal", json=payload).status_code == 422


def test_arbitrary_path_field_is_rejected(client: TestClient) -> None:
    payload = valid_payload()
    payload["snapshot_path"] = "C:/arbitrary.json"
    assert client.post("/v1/feasibility/dbct-terminal", json=payload).status_code == 422


def test_stale_reference_returns_404(client: TestClient) -> None:
    payload = valid_payload()
    payload["reference_id"] = "stale-reference"
    response = client.post("/v1/feasibility/dbct-terminal", json=payload)
    assert response.status_code == 404
    assert "not the installed DBCT snapshot" in response.json()["detail"]
