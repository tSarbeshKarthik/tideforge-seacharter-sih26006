"""Freight observation, dataset, chronology, and probabilistic forecast contracts.

These contracts define safe boundaries only. They do not train a model or
produce a forecast.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from domain.enums import CommodityType, Currency, ProvenanceQuality, VesselSizeClass
from domain.provenance import Provenance


class FreightMeasureType(StrEnum):
    """Semantically distinct freight targets; no implicit conversion is allowed."""

    VOYAGE_RATE_USD_PER_TONNE = "VOYAGE_RATE_USD_PER_TONNE"
    TIMECHARTER_USD_PER_DAY = "TIMECHARTER_USD_PER_DAY"
    FIXTURE_RATE_USD_PER_TONNE = "FIXTURE_RATE_USD_PER_TONNE"
    MARKET_INDEX = "MARKET_INDEX"


class FreightUnit(StrEnum):
    """Units admitted by the Phase C1 freight contracts."""

    USD_PER_METRIC_TONNE = "USD_PER_METRIC_TONNE"
    USD_PER_DAY = "USD_PER_DAY"
    INDEX_POINTS = "INDEX_POINTS"


class RouteDefinitionType(StrEnum):
    INTERNAL_REFERENCE = "INTERNAL_REFERENCE"
    EXTERNAL_BENCHMARK = "EXTERNAL_BENCHMARK"


class LocationType(StrEnum):
    PORT = "PORT"
    REGION = "REGION"
    COUNTRY = "COUNTRY"


class FreightProviderCategory(StrEnum):
    ENTERPRISE = "ENTERPRISE"
    LICENSED = "LICENSED"
    RESEARCH = "RESEARCH"
    SYNTHETIC = "SYNTHETIC"


class DatasetQualityStatus(StrEnum):
    UNASSESSED = "UNASSESSED"
    VALIDATED = "VALIDATED"
    VALIDATED_WITH_WARNINGS = "VALIDATED_WITH_WARNINGS"
    REJECTED = "REJECTED"


class LicenceStatus(StrEnum):
    VERIFIED = "VERIFIED"
    RESTRICTED = "RESTRICTED"
    UNKNOWN = "UNKNOWN"


class DatasetReadinessStatus(StrEnum):
    READY = "READY"
    READY_WITH_WARNINGS = "READY_WITH_WARNINGS"
    NOT_READY = "NOT_READY"


class DataQualityFlag(StrEnum):
    SOURCE_REVISED = "SOURCE_REVISED"
    ESTIMATED_VALUE = "ESTIMATED_VALUE"
    PARTIAL_RECORD = "PARTIAL_RECORD"
    TARGET_LEAKAGE_RISK = "TARGET_LEAKAGE_RISK"


class EvaluationMode(StrEnum):
    CHRONOLOGICAL_HOLDOUT = "CHRONOLOGICAL_HOLDOUT"
    ROLLING_WALK_FORWARD = "ROLLING_WALK_FORWARD"


_EXPECTED_MEASURE_FIELDS: dict[
    FreightMeasureType, tuple[FreightUnit, Currency | None]
] = {
    FreightMeasureType.VOYAGE_RATE_USD_PER_TONNE: (
        FreightUnit.USD_PER_METRIC_TONNE,
        Currency.USD,
    ),
    FreightMeasureType.FIXTURE_RATE_USD_PER_TONNE: (
        FreightUnit.USD_PER_METRIC_TONNE,
        Currency.USD,
    ),
    FreightMeasureType.TIMECHARTER_USD_PER_DAY: (
        FreightUnit.USD_PER_DAY,
        Currency.USD,
    ),
    FreightMeasureType.MARKET_INDEX: (FreightUnit.INDEX_POINTS, None),
}


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware.")


class FreightLocationReference(BaseModel):
    """Stable route endpoint without inventing a port or benchmark code."""

    model_config = ConfigDict(frozen=True)

    location_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,63}$")
    name: str = Field(min_length=1)
    location_type: LocationType
    country_iso2: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")


class FreightRoute(BaseModel):
    """Stable internal or externally defined route identity."""

    model_config = ConfigDict(frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    route_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    name: str = Field(min_length=1)
    definition_type: RouteDefinitionType
    origin: FreightLocationReference
    destination: FreightLocationReference
    commodities: tuple[CommodityType, ...] = ()
    vessel_classes: tuple[VesselSizeClass, ...] = ()
    is_commercial_benchmark: bool = False
    benchmark_provider: str | None = None
    notes: str | None = None
    provenance: Provenance | None = None

    @model_validator(mode="after")
    def validate_identity(self) -> FreightRoute:
        if self.origin.location_id == self.destination.location_id:
            raise ValueError("Route origin and destination must differ.")
        if len(self.commodities) != len(set(self.commodities)):
            raise ValueError("Route commodities must be unique.")
        if len(self.vessel_classes) != len(set(self.vessel_classes)):
            raise ValueError("Route vessel classes must be unique.")
        if self.definition_type == RouteDefinitionType.INTERNAL_REFERENCE:
            if self.is_commercial_benchmark or self.benchmark_provider is not None:
                raise ValueError(
                    "An internal TideForge route must not masquerade as a commercial benchmark."
                )
        elif not self.is_commercial_benchmark or not self.benchmark_provider:
            raise ValueError(
                "An external benchmark route requires its benchmark provider and flag."
            )
        return self


class FreightRouteRegistry(BaseModel):
    """Versioned registry of internal references and licensed benchmark identities."""

    model_config = ConfigDict(frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    routes: tuple[FreightRoute, ...]

    @model_validator(mode="after")
    def validate_unique_routes(self) -> FreightRouteRegistry:
        route_ids = [route.route_id for route in self.routes]
        if len(route_ids) != len(set(route_ids)):
            raise ValueError("Freight route identifiers must be unique.")
        return self


class FreightMarketObservation(BaseModel):
    """One canonical, explicitly typed historical freight observation."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    observation_id: UUID = Field(default_factory=uuid4)
    observed_at: datetime
    observation_date: date
    measure_type: FreightMeasureType
    value: float = Field(strict=True, gt=0)
    unit: FreightUnit
    currency: Currency | None = None
    route_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    vessel_class: VesselSizeClass | None = None
    vessel_imo_number: str | None = Field(default=None, pattern=r"^\d{7}$")
    vessel_name: str | None = Field(default=None, min_length=1)
    commodity: CommodityType | None = None
    parcel_tonnage: float | None = Field(default=None, gt=0)
    origin_location_id: str | None = Field(
        default=None, pattern=r"^[A-Z0-9][A-Z0-9._-]{2,63}$"
    )
    destination_location_id: str | None = Field(
        default=None, pattern=r"^[A-Z0-9][A-Z0-9._-]{2,63}$"
    )
    fixture_date: date | None = None
    laycan_start: date | None = None
    laycan_end: date | None = None
    provenance: Provenance
    is_synthetic: bool
    quality_flags: tuple[DataQualityFlag, ...] = ()
    notes: str | None = None

    @field_validator("observed_at")
    @classmethod
    def validate_observed_at(cls, value: datetime) -> datetime:
        _require_aware(value, "observed_at")
        return value

    @model_validator(mode="after")
    def validate_semantics(self) -> FreightMarketObservation:
        expected_unit, expected_currency = _EXPECTED_MEASURE_FIELDS[self.measure_type]
        if self.unit != expected_unit or self.currency != expected_currency:
            raise ValueError(
                f"{self.measure_type.value} requires unit={expected_unit.value} and "
                f"currency={expected_currency.value if expected_currency else None}; "
                "freight measures are never converted implicitly."
            )
        if self.is_synthetic != self.provenance.is_synthetic:
            raise ValueError("Observation synthetic flag must match its provenance.")
        if self.is_synthetic and self.provenance.quality_class != ProvenanceQuality.SYNTHETIC:
            raise ValueError("Synthetic observations require SYNTHETIC provenance.")
        if not self.is_synthetic and self.provenance.quality_class == ProvenanceQuality.SYNTHETIC:
            raise ValueError("Real observations cannot carry SYNTHETIC provenance.")
        if (self.laycan_start is None) != (self.laycan_end is None):
            raise ValueError("Laycan start and end must either both be known or both be null.")
        if (
            self.laycan_start is not None
            and self.laycan_end is not None
            and self.laycan_end < self.laycan_start
        ):
            raise ValueError("Laycan end must not precede laycan start.")
        if len(self.quality_flags) != len(set(self.quality_flags)):
            raise ValueError("Observation quality flags must be unique.")
        return self


class FreightDatasetManifest(BaseModel):
    """Machine-readable identity and lineage for a historical freight dataset."""

    model_config = ConfigDict(frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    dataset_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    dataset_version: str = Field(min_length=1)
    title: str = Field(min_length=1)
    provider_category: FreightProviderCategory
    provider_name: str = Field(min_length=1)
    licence_class: str | None = None
    licence_status: LicenceStatus = LicenceStatus.UNKNOWN
    source_reference: str | None = None
    imported_at: datetime
    observation_period_start: date | None = None
    observation_period_end: date | None = None
    observation_count: int = Field(ge=0)
    measure_types: tuple[FreightMeasureType, ...] = Field(min_length=1)
    route_coverage: tuple[str, ...] = ()
    vessel_class_coverage: tuple[VesselSizeClass, ...] = ()
    is_synthetic: bool
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    quality_status: DatasetQualityStatus = DatasetQualityStatus.UNASSESSED
    known_limitations: tuple[str, ...] = ()
    provenance: Provenance

    @field_validator("imported_at")
    @classmethod
    def validate_imported_at(cls, value: datetime) -> datetime:
        _require_aware(value, "imported_at")
        return value

    @model_validator(mode="after")
    def validate_manifest(self) -> FreightDatasetManifest:
        if (self.observation_period_start is None) != (
            self.observation_period_end is None
        ):
            raise ValueError("Observation period start and end must be supplied together.")
        if (
            self.observation_period_start is not None
            and self.observation_period_end is not None
            and self.observation_period_end < self.observation_period_start
        ):
            raise ValueError("Observation period end must not precede its start.")
        if len(self.measure_types) != len(set(self.measure_types)):
            raise ValueError("Manifest freight measure types must be unique.")
        if len(self.route_coverage) != len(set(self.route_coverage)):
            raise ValueError("Manifest route coverage must be unique.")
        if len(self.vessel_class_coverage) != len(set(self.vessel_class_coverage)):
            raise ValueError("Manifest vessel-class coverage must be unique.")
        if self.is_synthetic != self.provenance.is_synthetic:
            raise ValueError("Manifest synthetic flag must match its provenance.")
        if self.is_synthetic:
            if self.provider_category != FreightProviderCategory.SYNTHETIC:
                raise ValueError("Synthetic manifests require the SYNTHETIC provider category.")
            if self.provenance.quality_class != ProvenanceQuality.SYNTHETIC:
                raise ValueError("Synthetic manifests require SYNTHETIC provenance.")
        elif self.provider_category == FreightProviderCategory.SYNTHETIC:
            raise ValueError("A real dataset cannot use the SYNTHETIC provider category.")
        return self


class DatasetVersionReference(BaseModel):
    """Immutable dataset reference recorded by future forecasting runs."""

    model_config = ConfigDict(frozen=True)

    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class ExternalExplanatoryFeature(BaseModel):
    """Feature value with the time at which it became legally available to a model."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    feature_id: str = Field(min_length=1)
    value: float | str | bool
    observed_at: datetime
    available_at: datetime
    source_version: str = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def validate_availability(self) -> ExternalExplanatoryFeature:
        _require_aware(self.observed_at, "feature observed_at")
        _require_aware(self.available_at, "feature available_at")
        if self.available_at < self.observed_at:
            raise ValueError("Feature availability cannot precede its observation time.")
        return self


class ForecastHorizon(BaseModel):
    model_config = ConfigDict(frozen=True)

    target_timestamps: tuple[datetime, ...] = Field(min_length=1)

    @field_validator("target_timestamps")
    @classmethod
    def validate_targets(cls, values: tuple[datetime, ...]) -> tuple[datetime, ...]:
        for value in values:
            _require_aware(value, "forecast target timestamp")
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Forecast target timestamps must be unique and chronological.")
        return values


class FreightForecastRequest(BaseModel):
    """Engine-independent future forecasting input; execution is not implemented."""

    model_config = ConfigDict(frozen=True)

    contract_version: Literal["1.0"] = "1.0"
    target_measure: FreightMeasureType
    target_unit: FreightUnit
    target_currency: Currency | None = None
    route: FreightRoute
    vessel_class: VesselSizeClass
    as_of: datetime
    horizon: ForecastHorizon
    historical_observations: tuple[FreightMarketObservation, ...] = Field(min_length=1)
    dataset_versions: tuple[DatasetVersionReference, ...] = Field(min_length=1)
    feature_set_version: str = Field(min_length=1)
    external_features: tuple[ExternalExplanatoryFeature, ...] = ()
    allow_synthetic_data: bool = False
    allow_mixed_real_and_synthetic: bool = False

    @model_validator(mode="after")
    def validate_forecast_input(self) -> FreightForecastRequest:
        _require_aware(self.as_of, "forecast as_of")
        expected_unit, expected_currency = _EXPECTED_MEASURE_FIELDS[self.target_measure]
        if self.target_unit != expected_unit or self.target_currency != expected_currency:
            raise ValueError("Forecast target measure, unit, and currency are incompatible.")
        if self.route.vessel_classes and self.vessel_class not in self.route.vessel_classes:
            raise ValueError("Forecast vessel class is not applicable to the selected route.")
        if any(target <= self.as_of for target in self.horizon.target_timestamps):
            raise ValueError("Every forecast target must be later than the as-of timestamp.")
        dataset_identities = [
            (item.dataset_id, item.dataset_version, item.content_sha256)
            for item in self.dataset_versions
        ]
        if len(dataset_identities) != len(set(dataset_identities)):
            raise ValueError("Forecast dataset-version references must be unique.")
        synthetic_values = {item.is_synthetic for item in self.historical_observations}
        if True in synthetic_values and not self.allow_synthetic_data:
            raise ValueError("Synthetic historical data requires explicit opt-in.")
        if len(synthetic_values) > 1 and not self.allow_mixed_real_and_synthetic:
            raise ValueError("Mixed real and synthetic histories require explicit opt-in.")
        for observation in self.historical_observations:
            if observation.observed_at > self.as_of:
                raise ValueError("Historical observations must be available by forecast as-of.")
            if observation.measure_type != self.target_measure:
                raise ValueError("Historical freight measures must match the forecast target.")
            if observation.unit != self.target_unit:
                raise ValueError("Historical units must match the forecast target unit.")
            if observation.route_id != self.route.route_id:
                raise ValueError("Historical observations must match the forecast route.")
            if (
                observation.vessel_class is not None
                and observation.vessel_class != self.vessel_class
            ):
                raise ValueError("Historical vessel class conflicts with the forecast request.")
        if any(feature.available_at > self.as_of for feature in self.external_features):
            raise ValueError("External features unavailable at as-of would leak future data.")
        return self


class TrainingWindowMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: datetime
    end: datetime
    training_cutoff: datetime

    @model_validator(mode="after")
    def validate_window(self) -> TrainingWindowMetadata:
        for label, value in (
            ("training start", self.start),
            ("training end", self.end),
            ("training cutoff", self.training_cutoff),
        ):
            _require_aware(value, label)
        if self.end < self.start or self.training_cutoff < self.end:
            raise ValueError("Training window must end on or before its cutoff.")
        return self


class CalibrationMetadata(BaseModel):
    """Optional measured calibration evidence; absence means not yet established."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    evaluation_id: str = Field(min_length=1)
    assessed_at: datetime
    out_of_sample_observations: int = Field(gt=0)
    pinball_loss: float | None = Field(default=None, ge=0)
    interval_coverage: float | None = Field(default=None, ge=0, le=1)
    notes: str | None = None

    @field_validator("assessed_at")
    @classmethod
    def validate_assessed_at(cls, value: datetime) -> datetime:
        _require_aware(value, "calibration assessed_at")
        return value


class FreightForecastDistribution(BaseModel):
    """One future probabilistic output contract; no producer exists in Phase C1."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    forecast_contract_version: Literal["1.0"] = "1.0"
    forecast_id: UUID = Field(default_factory=uuid4)
    generated_at: datetime
    as_of: datetime
    target_timestamp: datetime
    target_measure: FreightMeasureType
    unit: FreightUnit
    currency: Currency | None = None
    route_id: str = Field(min_length=1)
    vessel_class: VesselSizeClass
    p10: float = Field(strict=True, gt=0)
    p25: float = Field(strict=True, gt=0)
    p50: float = Field(strict=True, gt=0)
    p75: float = Field(strict=True, gt=0)
    p90: float = Field(strict=True, gt=0)
    model_id: str = Field(min_length=1)
    model_version: str = Field(min_length=1)
    feature_set_version: str = Field(min_length=1)
    dataset_versions: tuple[DatasetVersionReference, ...] = Field(min_length=1)
    training_window: TrainingWindowMetadata
    calibration: CalibrationMetadata | None = None

    @model_validator(mode="after")
    def validate_distribution(self) -> FreightForecastDistribution:
        for label, value in (
            ("generated_at", self.generated_at),
            ("as_of", self.as_of),
            ("target_timestamp", self.target_timestamp),
        ):
            _require_aware(value, label)
        expected_unit, expected_currency = _EXPECTED_MEASURE_FIELDS[self.target_measure]
        if self.unit != expected_unit or self.currency != expected_currency:
            raise ValueError("Forecast measure, unit, and currency are incompatible.")
        if self.generated_at < self.as_of:
            raise ValueError("Forecast generation cannot precede its as-of timestamp.")
        if self.target_timestamp <= self.as_of:
            raise ValueError("Forecast target timestamp must be later than as-of.")
        values = (self.p10, self.p25, self.p50, self.p75, self.p90)
        if values != tuple(sorted(values)):
            raise ValueError("Forecast percentiles must satisfy p10 <= p25 <= p50 <= p75 <= p90.")
        if self.training_window.training_cutoff > self.as_of:
            raise ValueError("Training cutoff cannot be later than forecast as-of.")
        dataset_identities = [
            (item.dataset_id, item.dataset_version, item.content_sha256)
            for item in self.dataset_versions
        ]
        if len(dataset_identities) != len(set(dataset_identities)):
            raise ValueError("Forecast dataset-version references must be unique.")
        return self


class FreightForecastBatch(BaseModel):
    """Ensures returned distributions correspond exactly to the requested horizon."""

    model_config = ConfigDict(frozen=True)

    requested_target_timestamps: tuple[datetime, ...] = Field(min_length=1)
    distributions: tuple[FreightForecastDistribution, ...] = Field(min_length=1)

    @field_validator("requested_target_timestamps")
    @classmethod
    def validate_requested_targets(
        cls, values: tuple[datetime, ...]
    ) -> tuple[datetime, ...]:
        for value in values:
            _require_aware(value, "requested forecast target timestamp")
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Requested forecast targets must be unique and chronological.")
        return values

    @model_validator(mode="after")
    def validate_horizon_correspondence(self) -> FreightForecastBatch:
        actual = tuple(item.target_timestamp for item in self.distributions)
        if actual != self.requested_target_timestamps:
            raise ValueError("Forecast outputs must correspond exactly to the requested horizon.")
        return self


class TimeSeriesWindow(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: datetime
    end: datetime

    @model_validator(mode="after")
    def validate_window(self) -> TimeSeriesWindow:
        _require_aware(self.start, "window start")
        _require_aware(self.end, "window end")
        if self.end <= self.start:
            raise ValueError("Time-series window end must be after its start.")
        return self


class TimeSeriesSplitContract(BaseModel):
    """Chronological evaluation discipline; random splitting is impossible by schema."""

    model_config = ConfigDict(frozen=True)

    evaluation_mode: EvaluationMode
    train: TimeSeriesWindow
    validation: TimeSeriesWindow
    test: TimeSeriesWindow
    random_split: Literal[False] = False
    walk_forward_step_days: int | None = Field(default=None, gt=0)
    feature_availability_policy: Literal["AS_OF_PREDICTION_TIME"] = (
        "AS_OF_PREDICTION_TIME"
    )

    @model_validator(mode="after")
    def validate_chronology(self) -> TimeSeriesSplitContract:
        if not (self.train.end < self.validation.start):
            raise ValueError("Training must end before validation starts.")
        if not (self.validation.end < self.test.start):
            raise ValueError("Validation must end before testing starts.")
        if self.evaluation_mode == EvaluationMode.ROLLING_WALK_FORWARD:
            if self.walk_forward_step_days is None:
                raise ValueError("Walk-forward evaluation requires a positive step size.")
        elif self.walk_forward_step_days is not None:
            raise ValueError("Holdout evaluation must not declare a walk-forward step.")
        return self


class DatasetReadinessConfiguration(BaseModel):
    """Documented, configurable readiness thresholds; defaults add no row quota."""

    model_config = ConfigDict(frozen=True)

    minimum_temporal_coverage_days: int = Field(default=0, ge=0)
    maximum_gap_days: int | None = Field(default=None, gt=0)
    require_single_measure_type: bool = True
    allow_mixed_real_and_synthetic: bool = False


class ObservationCoverageReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    observation_count: int = Field(ge=0)
    period_start: date | None = None
    period_end: date | None = None
    temporal_coverage_days: int | None = Field(default=None, ge=0)
    maximum_observed_gap_days: int | None = Field(default=None, ge=0)


class DatasetReadinessReport(BaseModel):
    """Explainable data-quality report with no fabricated composite score."""

    model_config = ConfigDict(frozen=True)

    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    status: DatasetReadinessStatus
    observation_coverage: ObservationCoverageReport
    route_coverage: tuple[str, ...]
    vessel_class_coverage: tuple[VesselSizeClass, ...]
    measure_types: tuple[FreightMeasureType, ...]
    missingness_counts: dict[str, int]
    provenance_quality: ProvenanceQuality
    licence_status: LicenceStatus
    synthetic_observation_percentage: float = Field(ge=0, le=100)
    critical_errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    configuration: DatasetReadinessConfiguration

    @model_validator(mode="after")
    def validate_status_reasons(self) -> DatasetReadinessReport:
        if self.status == DatasetReadinessStatus.NOT_READY and not self.critical_errors:
            raise ValueError("NOT_READY requires at least one critical error.")
        if self.status == DatasetReadinessStatus.READY_WITH_WARNINGS and not self.warnings:
            raise ValueError("READY_WITH_WARNINGS requires at least one warning.")
        if self.status == DatasetReadinessStatus.READY and (
            self.critical_errors or self.warnings
        ):
            raise ValueError("READY cannot contain critical errors or warnings.")
        return self


class DatasetRegistryEntry(BaseModel):
    """Metadata-only registry entry; raw observations are never exposed."""

    model_config = ConfigDict(frozen=True)

    manifest: FreightDatasetManifest
    readiness: DatasetReadinessReport

    @model_validator(mode="after")
    def validate_identity(self) -> DatasetRegistryEntry:
        if (
            self.manifest.dataset_id != self.readiness.dataset_id
            or self.manifest.dataset_version != self.readiness.dataset_version
        ):
            raise ValueError("Registry manifest and readiness identities must match.")
        return self


class FreightDatasetRegistry(BaseModel):
    model_config = ConfigDict(frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    entries: tuple[DatasetRegistryEntry, ...] = ()

    @model_validator(mode="after")
    def validate_unique_datasets(self) -> FreightDatasetRegistry:
        identities = [
            (entry.manifest.dataset_id, entry.manifest.dataset_version)
            for entry in self.entries
        ]
        if len(identities) != len(set(identities)):
            raise ValueError("Dataset registry identities must be unique.")
        return self
