"""Fail-closed lookup boundary for installed freight forecasting artifacts."""

from __future__ import annotations

import hashlib
import json
import pickle
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from domain.freight_forecasting import (
    CalibrationMetadata,
    DatasetVersionReference,
    FreightForecastDistribution,
    TrainingWindowMetadata,
)
from domain.ml_forecasting import (
    CalibrationStatus,
    ForecastAvailabilityStatus,
    FreightForecastExecutionRequest,
    FreightForecastExecutionResult,
    FreightModelEvaluationArtifact,
    FreightModelRegistry,
    ModelPromotionStatus,
)
from forecasting.evaluation import repair_quantile_crossing
from forecasting.models import (
    GradientBoostingForecastModel,
    GradientBoostingQuantileBundle,
)

DEFAULT_MODEL_REGISTRY_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "reference" / "freight" / "model_registry.json"
)
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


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
    """Execute only checksum-verified, installed historical research artifacts."""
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
    if matching is None:
        return FreightForecastExecutionResult(
            status=ForecastAvailabilityStatus.MODEL_ARTIFACT_MISSING,
            request=request,
            promotion_status=ModelPromotionStatus.INSUFFICIENT_EVIDENCE,
            calibration_status=CalibrationStatus.NOT_ASSESSED,
            source_limitations=(
                "No matching frozen model artifact is installed for the requested identity "
                "and horizon.",
            ),
        )
    try:
        artifact_path = (REPOSITORY_ROOT / matching.artifact_path).resolve()
        evaluation_path = (REPOSITORY_ROOT / matching.evaluation_path).resolve()
        if not artifact_path.is_relative_to(REPOSITORY_ROOT) or not evaluation_path.is_relative_to(
            REPOSITORY_ROOT
        ):
            raise ModelRegistryError("Model registry path escapes the repository root.")
        artifact_payload = artifact_path.read_bytes()
        evaluation_payload = evaluation_path.read_bytes()
        if hashlib.sha256(artifact_payload).hexdigest() != matching.artifact_sha256:
            raise ModelRegistryError("Installed model artifact checksum mismatch.")
        if hashlib.sha256(evaluation_payload).hexdigest() != matching.evaluation_sha256:
            raise ModelRegistryError("Installed evaluation artifact checksum mismatch.")
        evaluation = FreightModelEvaluationArtifact.model_validate_json(evaluation_payload)
        bundle: dict[str, Any] = pickle.loads(artifact_payload)  # noqa: S301
        point_model = bundle.get("point_model")
        quantile_model = bundle.get("quantile_model")
        serving_examples = bundle.get("serving_examples")
        if not isinstance(point_model, GradientBoostingForecastModel) or not isinstance(
            quantile_model, GradientBoostingQuantileBundle
        ):
            raise ModelRegistryError("Installed model artifact has an invalid model type.")
        if not isinstance(serving_examples, dict):
            raise ModelRegistryError("Installed model artifact has no feature snapshots.")
        snapshot = serving_examples.get(request.as_of.date().isoformat())
        if not isinstance(snapshot, dict):
            raise ModelRegistryError(
                "This research artifact serves only archived final-holdout as-of dates."
            )
        names = snapshot.get("feature_names")
        values = snapshot.get("feature_values")
        target_date_text = snapshot.get("target_date")
        if (
            not isinstance(names, tuple)
            or not isinstance(values, tuple)
            or not isinstance(target_date_text, str)
        ):
            raise ModelRegistryError("Installed feature snapshot schema is invalid.")
        try:
            current_index_points = float(values[names.index("current_level")])
        except (ValueError, IndexError, TypeError) as exc:
            raise ModelRegistryError(
                "Installed feature snapshot has no valid current index level."
            ) from exc
        target_date = date.fromisoformat(target_date_text)
        point_forecast = point_model.predict((values,))[0]
        quantiles = repair_quantile_crossing(quantile_model.predict((values,))[0])
        if point_forecast <= 0 or quantiles[0] <= 0:
            raise ModelRegistryError("Installed model produced invalid non-positive index levels.")
    except (OSError, ValueError, TypeError, pickle.UnpicklingError, ModelRegistryError) as exc:
        return FreightForecastExecutionResult(
            status=ForecastAvailabilityStatus.MODEL_ARTIFACT_MISSING,
            request=request,
            dataset_version=matching.dataset_version,
            model_version=matching.model_version,
            promotion_status=matching.promotion_status,
            target_use_status=matching.target_use_status,
            dataset_source_reference=matching.dataset_source_reference,
            licence_class=matching.licence_class,
            calibration_status=CalibrationStatus.NOT_ASSESSED,
            source_limitations=(*matching.limitations, str(exc)),
        )

    def at_midnight(value: date) -> datetime:
        return datetime.combine(value, datetime.min.time(), tzinfo=UTC)

    target_timestamp = at_midnight(target_date)
    calibration = evaluation.probabilistic_metrics
    distribution = FreightForecastDistribution(
        generated_at=datetime.now(UTC),
        as_of=request.as_of,
        target_timestamp=target_timestamp,
        target_measure=request.target_measure,
        unit=request.target_unit,
        currency=None,
        route_id="MARKET-PANAMAX",
        vessel_class=request.vessel_class,
        p10=quantiles[0],
        p25=quantiles[1],
        p50=quantiles[2],
        p75=quantiles[3],
        p90=quantiles[4],
        model_id=matching.model_id,
        model_version=matching.model_version,
        feature_set_version=evaluation.feature_set_version,
        dataset_versions=(
            DatasetVersionReference(
                dataset_id=matching.dataset_id,
                dataset_version=matching.dataset_version,
                content_sha256=evaluation.data_sha256,
            ),
        ),
        training_window=TrainingWindowMetadata(
            start=at_midnight(evaluation.train_start),
            end=at_midnight(evaluation.final_training_cutoff),
            training_cutoff=at_midnight(evaluation.final_training_cutoff),
        ),
        calibration=(
            CalibrationMetadata(
                evaluation_id=evaluation.evaluation_id,
                assessed_at=evaluation.created_at,
                out_of_sample_observations=calibration.observations,
                pinball_loss=calibration.mean_pinball_loss,
                interval_coverage=calibration.p10_p90_coverage,
                notes="Measured on the single archived final chronological holdout.",
            )
            if calibration is not None
            else None
        ),
    )
    return FreightForecastExecutionResult(
        status=ForecastAvailabilityStatus.AVAILABLE,
        request=request,
        dataset_version=matching.dataset_version,
        model_version=matching.model_version,
        training_cutoff=at_midnight(evaluation.final_training_cutoff),
        target_timestamp=target_timestamp,
        current_index_points=current_index_points,
        distribution=distribution,
        point_forecast=point_forecast,
        promotion_status=matching.promotion_status,
        strongest_baseline=evaluation.strongest_baseline,
        relative_mae_change=evaluation.relative_mae_change,
        target_use_status=matching.target_use_status,
        dataset_source_reference=matching.dataset_source_reference,
        licence_class=matching.licence_class,
        calibration_status=(
            CalibrationStatus.MEASURED
            if calibration is not None
            else CalibrationStatus.NOT_ASSESSED
        ),
        source_limitations=matching.limitations,
    )
