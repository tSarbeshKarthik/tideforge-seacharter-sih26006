"""API tests for POST /v1/routes/maritime."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
from routes.scgraph import ScgraphMaritimeDistanceProvider

SUBSET_GRAPH = Path(__file__).parent / "fixtures" / "marnet_tf_rc01_subset.graphjson"
SUBSET_SHA256 = "c2360219e94fa15d43dc411d6749606b14a1f185bb4c939383be1ce6b42a0601"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    route_provider = ScgraphMaritimeDistanceProvider(
        network_path=SUBSET_GRAPH,
        network_sha256=SUBSET_SHA256,
        network_version="marnet-3.4.1-tf-rc01-subset",
        clock=lambda: datetime(2026, 9, 5, tzinfo=UTC),
    )
    monkeypatch.setattr(main, "_installed_maritime_provider", lambda: route_provider)
    return TestClient(main.app)


def payload() -> dict[str, str]:
    return {
        "route_id": "TF-RC01-DBCT-PARADIP",
        "origin_location_id": "DBCT",
        "destination_location_id": "PORT-PARADIP",
    }


def test_api_returns_reproducible_maritime_approximation(client: TestClient) -> None:
    response = client.post("/v1/routes/maritime", json=payload())
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "RESOLVED"
    assert body["route_classification"] == "MARITIME_ROUTE_APPROXIMATION"
    assert body["provider_version"] == "3.4.1"
    assert body["distance"]["provider_unit"] == "km"
    assert body["geometry"]["type"] == "LineString"
    assert body["origin"]["snap"]["exceeds_warning_threshold"] is True
    assert len(body["fingerprint"]["fingerprint"]) == 64


def test_api_rejects_arbitrary_provider_path(client: TestClient) -> None:
    body = payload()
    body["network_path"] = "C:/untrusted.graphjson"
    response = client.post("/v1/routes/maritime", json=body)
    assert response.status_code == 422


def test_api_rejects_invalid_routing_option(client: TestClient) -> None:
    body: dict[str, object] = payload()
    body["options"] = {"algorithm": "unknown"}
    response = client.post("/v1/routes/maritime", json=body)
    assert response.status_code == 422


def test_api_reports_unknown_endpoint(client: TestClient) -> None:
    body = payload()
    body["origin_location_id"] = "PORT-UNKNOWN"
    response = client.post("/v1/routes/maritime", json=body)
    assert response.status_code == 404
    assert response.json()["detail"] == "Unknown maritime origin reference: PORT-UNKNOWN"
