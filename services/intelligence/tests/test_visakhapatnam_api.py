"""API contract tests for layered Visakhapatnam berth references."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def valid_payload() -> dict[str, object]:
    return {
        "port_id": "PORT-VISAKHAPATNAM",
        "berth_id": "VPA-BERTH-24",
        "vessel": {
            "name": "SYNTHETIC API CONTRACT VESSEL",
            "size_class": "CAPESIZE",
            "deadweight_tonnes": 180000,
            "loa_metres": 285,
            "beam_metres": 45,
            "draft_laden_metres": 17.5,
            "provenance": {
                "source_name": "Synthetic test fixture",
                "source_url": None,
                "publisher": "TideForge test suite",
                "retrieved_at": None,
                "effective_date": None,
                "license_class": None,
                "quality_class": "SYNTHETIC",
                "is_synthetic": True,
                "notes": "Deterministic API test input only.",
            },
        },
        "commodity": "COKING_COAL",
        "operational_context": {
            "movement_period": "DAY",
            "tide_requirement_confirmed": True,
            "two_pilots_confirmed": True,
            "adjacent_berths": [{"berth_code": "OB-I", "occupied": False}],
        },
    }


def test_get_returns_authoritative_26_berth_snapshot(client: TestClient) -> None:
    response = client.get("/v1/ports/visakhapatnam/berths")
    assert response.status_code == 200
    payload = response.json()
    assert payload["schema_version"] == "2.0"
    assert payload["record_count"] == len(payload["berths"]) == 26
    assert payload["port"]["port_id"] == "PORT-VISAKHAPATNAM"
    assert payload["static_source"]["provenance"]["quality_class"] == "AUTHORITATIVE"
    assert "snapshot_path" not in response.text


def test_get_exposes_layered_vgcb_without_collapsing_sources(client: TestClient) -> None:
    payload = client.get("/v1/ports/visakhapatnam/berths").json()
    berth = next(item for item in payload["berths"] if item["berth_id"] == "VPA-BERTH-24")
    overlay = payload["operational_overlays"][0]
    assert berth["source_cargo"] == "Coal"
    assert berth["static_limits"]["max_beam_metres"] is None
    assert overlay["source_layer"] == "CURRENT_OPERATIONAL_RESTRICTION"
    assert overlay["current_limits"]["max_beam_metres"] == 50


def test_post_returns_explained_conditional_result(client: TestClient) -> None:
    response = client.post("/v1/feasibility/port-berth", json=valid_payload())
    assert response.status_code == 200
    payload = response.json()
    assert payload["overall_status"] == "CONDITIONAL"
    assert payload["port_id"] == "PORT-VISAKHAPATNAM"
    assert len(payload["checks"]) == len(payload["reasons"])
    assert any(item["check"] == "TIDE" for item in payload["checks"])


def test_post_rejects_excess_beam(client: TestClient) -> None:
    payload = valid_payload()
    payload["vessel"]["beam_metres"] = 50.1  # type: ignore[index]
    response = client.post("/v1/feasibility/port-berth", json=payload)
    assert response.status_code == 200
    assert response.json()["overall_status"] == "REJECTED"


def test_post_rejects_extra_filesystem_field(client: TestClient) -> None:
    payload = valid_payload()
    payload["snapshot_path"] = "C:/arbitrary.json"
    assert client.post("/v1/feasibility/port-berth", json=payload).status_code == 422


def test_unknown_port_and_berth_return_404(client: TestClient) -> None:
    payload = valid_payload()
    payload["port_id"] = "PORT-NOT-INSTALLED"
    assert client.post("/v1/feasibility/port-berth", json=payload).status_code == 404
    payload = valid_payload()
    payload["berth_id"] = "VPA-BERTH-99"
    assert client.post("/v1/feasibility/port-berth", json=payload).status_code == 404
