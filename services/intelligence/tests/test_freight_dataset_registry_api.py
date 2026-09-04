"""Metadata registry and freight dataset API tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
from domain.freight_forecasting import DatasetRegistryEntry, FreightDatasetRegistry
from forecasting import (
    DatasetRegistryError,
    assess_dataset_readiness,
    load_freight_dataset_registry,
    load_freight_route_registry,
)
from main import app
from tests.test_freight_dataset_readiness import manifest, ready_observations


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def populated_registry() -> FreightDatasetRegistry:
    rows = ready_observations()
    dataset_manifest = manifest(rows)
    return FreightDatasetRegistry(
        entries=(
            DatasetRegistryEntry(
                manifest=dataset_manifest,
                readiness=assess_dataset_readiness(dataset_manifest, rows),
            ),
        )
    )


def test_installed_registry_is_valid_and_intentionally_empty() -> None:
    registry = load_freight_dataset_registry()
    assert registry.schema_version == "1.0"
    assert registry.entries == ()


def test_internal_route_registry_is_valid_and_not_a_commercial_benchmark() -> None:
    registry = load_freight_route_registry()
    assert len(registry.routes) == 1
    route = registry.routes[0]
    assert route.route_id == "TF-ROUTE-QLD-PARADIP-COKING-COAL"
    assert route.is_commercial_benchmark is False
    assert route.benchmark_provider is None


def test_malformed_registry_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    path.write_text('{"schema_version":"1.0","entries":[{}]}', encoding="utf-8")
    with pytest.raises(DatasetRegistryError, match="Invalid freight dataset registry"):
        load_freight_dataset_registry(path)


def test_dataset_list_api_returns_metadata_only(client: TestClient) -> None:
    response = client.get("/v1/freight/datasets")
    assert response.status_code == 200
    assert response.json() == {"schema_version": "1.0", "entries": []}
    assert "filesystem" not in response.text.casefold()
    assert "raw_observations" not in response.text


def test_dataset_readiness_api_returns_report(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = populated_registry()
    monkeypatch.setattr(main, "load_freight_dataset_registry", lambda: registry)
    dataset_id = registry.entries[0].manifest.dataset_id
    response = client.get(f"/v1/freight/datasets/{dataset_id}/readiness")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "READY"
    assert "score" not in payload
    assert "observations" not in payload


def test_unknown_dataset_readiness_returns_404(client: TestClient) -> None:
    response = client.get("/v1/freight/datasets/NOT-INSTALLED/readiness")
    assert response.status_code == 404
    assert "Unknown freight dataset" in response.json()["detail"]


def test_registry_failure_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> FreightDatasetRegistry:
        raise DatasetRegistryError("offline test failure")

    monkeypatch.setattr(main, "load_freight_dataset_registry", fail)
    response = client.get("/v1/freight/datasets")
    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Validated freight dataset metadata registry is unavailable."
    )
