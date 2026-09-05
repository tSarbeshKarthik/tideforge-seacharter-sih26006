"""Metadata-only freight dataset registry loading."""

from __future__ import annotations

import json
from pathlib import Path

from domain.freight_forecasting import (
    DatasetReadinessReport,
    FreightDatasetRegistry,
    FreightRouteRegistry,
)
from forecasting.source_ingestion import ExternalSourceRegistry

DEFAULT_FREIGHT_DATASET_REGISTRY_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "reference"
    / "freight"
    / "dataset_registry.json"
)
DEFAULT_FREIGHT_ROUTE_REGISTRY_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "reference"
    / "freight"
    / "routes.json"
)
DEFAULT_EXTERNAL_SOURCE_REGISTRY_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "reference"
    / "freight"
    / "supporting_source_registry.json"
)


class DatasetRegistryError(ValueError):
    """The metadata registry cannot be loaded or validated."""


def load_freight_dataset_registry(
    path: Path = DEFAULT_FREIGHT_DATASET_REGISTRY_PATH,
) -> FreightDatasetRegistry:
    try:
        return FreightDatasetRegistry.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise DatasetRegistryError(f"Invalid freight dataset registry: {exc}") from exc


def load_freight_route_registry(
    path: Path = DEFAULT_FREIGHT_ROUTE_REGISTRY_PATH,
) -> FreightRouteRegistry:
    try:
        return FreightRouteRegistry.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise DatasetRegistryError(f"Invalid freight route registry: {exc}") from exc


def load_external_source_registry(
    path: Path = DEFAULT_EXTERNAL_SOURCE_REGISTRY_PATH,
) -> ExternalSourceRegistry:
    try:
        return ExternalSourceRegistry.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise DatasetRegistryError(f"Invalid external source registry: {exc}") from exc


def readiness_for_dataset(
    registry: FreightDatasetRegistry,
    dataset_id: str,
) -> DatasetReadinessReport | None:
    return next(
        (
            entry.readiness
            for entry in registry.entries
            if entry.manifest.dataset_id == dataset_id
        ),
        None,
    )
