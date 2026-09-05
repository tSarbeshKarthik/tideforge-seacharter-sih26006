"""Fail-closed lookup boundary for installed freight forecasting artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from domain.ml_forecasting import (
    CalibrationStatus,
    ForecastAvailabilityStatus,
    FreightForecastExecutionRequest,
    FreightForecastExecutionResult,
    FreightModelRegistry,
    ModelPromotionStatus,
)

DEFAULT_MODEL_REGISTRY_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "reference" / "freight" / "model_registry.json"
)


class ModelRegistryError(ValueError):
    """The installed model registry is unavailable or invalid."""


def load_model_registry(path: Path = DEFAULT_MODEL_REGISTRY_PATH) -> FreightModelRegistry:
    try:
        return FreightModelRegistry.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ModelRegistryError(f"Invalid freight model registry: {exc}") from exc


def forecast_from_registry(
    request: FreightForecastExecutionRequest,
    registry: FreightModelRegistry,
) -> FreightForecastExecutionResult:
    """Return an explicit block until a matching evaluated artifact is installed."""
    if registry.availability_status == ForecastAvailabilityStatus.TARGET_DATA_BLOCKED:
        return FreightForecastExecutionResult(
            status=ForecastAvailabilityStatus.TARGET_DATA_BLOCKED,
            request=request,
            promotion_status=ModelPromotionStatus.INSUFFICIENT_EVIDENCE,
            calibration_status=CalibrationStatus.NOT_ASSESSED,
            source_limitations=registry.limitations,
        )
    matching = next(
        (
            item
            for item in registry.entries
            if item.dataset_id == request.dataset_id
            and item.model_id == request.model_id
            and item.target_series_id == request.target_series_id
            and item.horizon_observations == request.horizon_observations
        ),
        None,
    )
    limitations: tuple[str, ...] = (
        "No matching frozen model artifact is installed for the requested identity and horizon.",
    )
    if matching is not None:
        limitations = (
            *matching.limitations,
            "Artifact execution requires an installed feature snapshot and is unavailable.",
        )
    return FreightForecastExecutionResult(
        status=ForecastAvailabilityStatus.MODEL_ARTIFACT_MISSING,
        request=request,
        dataset_version=matching.dataset_version if matching else None,
        model_version=matching.model_version if matching else None,
        promotion_status=ModelPromotionStatus.INSUFFICIENT_EVIDENCE,
        calibration_status=CalibrationStatus.NOT_ASSESSED,
        source_limitations=limitations,
    )
