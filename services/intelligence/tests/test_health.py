"""
Tests — FastAPI Health Endpoint
SIH2026 · SIH26006

Integration tests for GET /health.
"""

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class TestHealthEndpoint:
    def test_health_returns_200(self, client: TestClient) -> None:
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_status_is_ok(self, client: TestClient) -> None:
        data = client.get("/health").json()
        assert data["status"] == "ok"

    def test_health_service_name(self, client: TestClient) -> None:
        data = client.get("/health").json()
        assert data["service"] == "tideforge-intelligence"

    def test_health_phase(self, client: TestClient) -> None:
        data = client.get("/health").json()
        assert data["phase"] == "freight-ml-foundation"

    def test_health_engines_not_implemented(self, client: TestClient) -> None:
        data = client.get("/health").json()
        engines = data["engines_implemented"]
        assert engines["forecasting"] is True
        assert engines["feasibility"] is True
        assert engines["voyage"] is True
        assert engines["routing"] is True
        assert engines["simulation"] is False
        assert engines["optimization"] is False
        assert engines["decision"] is False

    def test_health_has_timestamp(self, client: TestClient) -> None:
        data = client.get("/health").json()
        assert "timestamp" in data
        assert len(data["timestamp"]) > 0

    def test_health_has_version(self, client: TestClient) -> None:
        data = client.get("/health").json()
        assert "version" in data
        assert data["version"] == "0.1.0"

    def test_health_content_type_json(self, client: TestClient) -> None:
        response = client.get("/health")
        assert "application/json" in response.headers["content-type"]
