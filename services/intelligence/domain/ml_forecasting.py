"""Contracts for reproducible freight-model evaluation and runtime serving."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.enums import VesselSizeClass
from domain.freight_forecasting import (
    FreightForecastDistribution,
    FreightMeasureType,
    FreightUnit,
)


class TargetFormulation(StrEnum):
    FUTURE_INDEX_LEVEL = "FUTURE_INDEX_LEVEL"
    FUTURE_LOG_RETURN = "FUTURE_LOG_RETURN"


class TargetUseStatus(StrEnum):
    APPROVED = "APPROVED"
    RESEARCH_EVALUATION_ONLY = "RESEARCH_EVALUATION_ONLY"
    BLOCKED = "BLOCKED"


class ModelPromotionStatus(StrEnum):
    BASELINE_WINNER = "BASELINE_WINNER"
    ML_WINNER = "ML_WINNER"
    NO_CLEAR_IMPROVEMENT = "NO_CLEAR_IMPROVEMENT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class ForecastAvailabilityStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    TARGET_DATA_BLOCKED = "TARGET_DATA_BLOCKED"
    MODEL_ARTIFACT_MISSING = "MODEL_ARTIFACT_MISSING"


class CalibrationStatus(StrEnum):
    MEASURED = "MEASURED"
    NOT_ASSESSED = "NOT_ASSESSED"


class TargetDataRights(BaseModel):
    """Human-supplied rights facts required in addition to a dataset manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    supplied_by: str = Field(min_length=1)
    redistribution_permitted: bool
    intended_use: Literal["PRODUCTION", "RESEARCH_EVALUATION_ONLY"]
    column_semantics: dict[str, str] = Field(min_length=1)

    @model_validator(mode="after")
    def require_pi_semantics(self) -> TargetDataRights:
        expected = {"Date", "HSI", "SI", "PI", "CI", "DTI", "CTI"}
        if any(not self.column_semantics.get(column) for column in expected):
            raise ValueError("Target rights metadata must define every target column semantic.")
        return self


class RegressionMetrics(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    observations: int = Field(gt=0)
    mae: float = Field(ge=0)
    rmse: float = Field(ge=0)
    smape: float | None = Field(default=None, ge=0, le=200)


class ProbabilisticMetrics(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    observations: int = Field(gt=0)
    mean_pinball_loss: float = Field(ge=0)
    p10_p90_coverage: float = Field(ge=0, le=1)
    mean_p10_p90_width: float = Field(ge=0)


class FreightModelEvaluationArtifact(BaseModel):
    """Immutable final-test evidence; absent target data means no such artifact."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    evaluation_id: str = Field(min_length=1)
    created_at: datetime
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    data_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    target_series_id: str = Field(min_length=1)
    target_formulation: TargetFormulation
    horizon_observations: int = Field(gt=0)
    train_start: date
    train_end: date
    validation_start: date
    validation_end: date
    test_start: date
    test_end: date
    model_id: str = Field(min_length=1)
    model_version: str = Field(min_length=1)
    feature_set_version: str = Field(min_length=1)
    random_seed: int
    baseline_metrics: dict[str, RegressionMetrics] = Field(min_length=1)
    model_metrics: RegressionMetrics
    probabilistic_metrics: ProbabilisticMetrics | None = None
    strongest_baseline: str = Field(min_length=1)
    relative_mae_change: float | None
    promotion_status: ModelPromotionStatus
    target_use_status: TargetUseStatus
    provenance_limitations: tuple[str, ...] = ()
    final_training_cutoff: date
    final_test_consumed_once: Literal[True] = True

    @model_validator(mode="after")
    def validate_chronology(self) -> FreightModelEvaluationArtifact:
        if not self.train_start <= self.train_end < self.validation_start:
            raise ValueError("Evaluation artifact train/validation dates are not chronological.")
        if not self.validation_start <= self.validation_end < self.test_start:
            raise ValueError("Evaluation artifact validation/test dates are not chronological.")
        if self.test_end < self.test_start:
            raise ValueError("Evaluation artifact test dates are invalid.")
        return self


class FreightForecastExecutionRequest(BaseModel):
    """Lookup request for an already frozen model; raw histories are never accepted."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    target_series_id: str = Field(min_length=1)
    target_measure: FreightMeasureType
    target_unit: FreightUnit
    route_id: str | None = None
    vessel_class: VesselSizeClass
    as_of: datetime
    horizon_observations: int = Field(gt=0, le=90)

    @model_validator(mode="after")
    def enforce_market_index_semantics(self) -> FreightForecastExecutionRequest:
        if self.as_of.tzinfo is None or self.as_of.utcoffset() is None:
            raise ValueError("Forecast as_of must be timezone-aware.")
        if self.target_measure == FreightMeasureType.MARKET_INDEX:
            if self.target_unit != FreightUnit.INDEX_POINTS:
                raise ValueError("Market-index forecasts must retain INDEX_POINTS.")
            if self.route_id is not None:
                raise ValueError("A market index is not a geographic route freight rate.")
            if self.target_series_id == "PI" and self.vessel_class != VesselSizeClass.PANAMAX:
                raise ValueError("PI is a Panamax market-index target.")
        elif self.route_id is None:
            raise ValueError("A route-rate forecast requires route_id.")
        return self


class FreightForecastExecutionResult(BaseModel):
    """Runtime result that can explicitly represent absence without fake numbers."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: ForecastAvailabilityStatus
    request: FreightForecastExecutionRequest
    dataset_version: str | None = None
    model_version: str | None = None
    training_cutoff: datetime | None = None
    target_timestamp: datetime | None = None
    current_index_points: float | None = Field(default=None, gt=0)
    distribution: FreightForecastDistribution | None = None
    point_forecast: float | None = None
    promotion_status: ModelPromotionStatus
    strongest_baseline: str | None = None
    relative_mae_change: float | None = None
    target_use_status: TargetUseStatus | None = None
    dataset_source_reference: str | None = None
    licence_class: str | None = None
    calibration_status: CalibrationStatus
    source_limitations: tuple[str, ...] = ()
    integration_signal: Literal["FREIGHT_MARKET_REGIME_SIGNAL"] = "FREIGHT_MARKET_REGIME_SIGNAL"
    route_rate_conversion_permitted: Literal[False] = False

    @model_validator(mode="after")
    def validate_availability(self) -> FreightForecastExecutionResult:
        if self.status == ForecastAvailabilityStatus.AVAILABLE:
            if (
                self.distribution is None
                or self.point_forecast is None
                or self.dataset_version is None
                or self.model_version is None
                or self.training_cutoff is None
                or self.target_timestamp is None
                or self.current_index_points is None
            ):
                raise ValueError("AVAILABLE requires forecast values and distribution.")
        elif (
            self.distribution is not None
            or self.point_forecast is not None
            or self.current_index_points is not None
        ):
            raise ValueError("Blocked forecast results must not contain numeric predictions.")
        return self


class FreightModelRegistryEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: str
    model_version: str
    dataset_id: str
    dataset_version: str
    artifact_path: str
    artifact_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    evaluation_path: str
    evaluation_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    dataset_source_reference: str
    licence_class: str
    target_series_id: str
    horizon_observations: int = Field(gt=0)
    promotion_status: ModelPromotionStatus
    target_use_status: TargetUseStatus
    limitations: tuple[str, ...] = ()


class ExperimentalResearchCandidateRegistryEntry(BaseModel):
    """Metadata-only candidate that cannot enter the serving registry."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str = Field(min_length=1)
    candidate_status: Literal["EXPERIMENTAL_RESEARCH_CANDIDATE"]
    target_series_id: Literal["PI"]
    target_formulation: Literal["FUTURE_LOG_RETURN"]
    horizon_published_sessions: Literal[10]
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    dataset_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    dataset_doi: str = Field(min_length=1)
    licence_class: Literal["CC-BY-4.0"]
    models: tuple[str, ...] = Field(min_length=1)
    ensemble_method: str = Field(min_length=1)
    random_state: int
    feature_schema: tuple[str, ...] = Field(min_length=1)
    cti_excluded: Literal[True]
    cmo_enabled: Literal[False]
    evaluation_class: Literal["RETROSPECTIVE_RESEARCH_ESTIMATE"]
    evidence_status: Literal["NOT_FRESH_PROMOTION_EVIDENCE"]
    promotion_status: Literal["PROMOTION_PENDING_FRESH_EVIDENCE"]
    promotion_eligible: Literal[False]
    fresh_evidence_requirement: str = Field(min_length=1)
    preferred_fresh_data: str = Field(min_length=1)
    runtime_serving_enabled: Literal[False]
    decision_engine_consumption_enabled: Literal[False]
    retrained_from_audited_source_data: Literal[True]
    supplied_serialized_artifact_loaded: Literal[False]
    evaluation_path: str = Field(min_length=1)
    evaluation_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def enforce_feature_boundary(self) -> ExperimentalResearchCandidateRegistryEntry:
        forbidden = {"Date", "HSI", "SI", "PI", "CI", "DTI", "CTI"}
        if forbidden.intersection(self.feature_schema):
            raise ValueError("Experimental candidate cannot contain raw index features.")
        return self


class FreightModelRegistry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    entries: tuple[FreightModelRegistryEntry, ...] = ()
    experimental_candidates: tuple[ExperimentalResearchCandidateRegistryEntry, ...] = ()
    availability_status: ForecastAvailabilityStatus
    limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_registry(self) -> FreightModelRegistry:
        identities = [(item.model_id, item.model_version) for item in self.entries]
        if len(identities) != len(set(identities)):
            raise ValueError("Model registry identities must be unique.")
        candidate_ids = [item.candidate_id for item in self.experimental_candidates]
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("Experimental candidate identities must be unique.")
        if self.availability_status == ForecastAvailabilityStatus.AVAILABLE and not self.entries:
            raise ValueError("AVAILABLE model registry cannot be empty.")
        return self
