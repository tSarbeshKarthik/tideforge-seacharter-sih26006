"""Route-rate forecasting v1: evidence, scope, temporal evaluation and serving contracts."""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from domain.enums import CommodityType
from domain.external_planning import PlanningModel, PlanningVesselClass
from domain.freight_fixtures import CommercialRateBasis
from domain.route_rate import RouteRateReadinessRequest


class ForecastBlock(StrEnum):
    MODEL_REQUIRED = "MODEL_REQUIRED"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    RIGHTS_BLOCKED = "RIGHTS_BLOCKED"
    SYNTHETIC_PRODUCTION_PROHIBITED = "SYNTHETIC_PRODUCTION_PROHIBITED"
    FUTURE_LABEL = "FUTURE_LABEL"
    FUTURE_FEATURE = "FUTURE_FEATURE"
    MISSING_FEATURE = "MISSING_FEATURE"
    STALE_HISTORY = "STALE_HISTORY"
    INSUFFICIENT_SUPPORT = "INSUFFICIENT_SUPPORT"
    SEGMENT_NOT_VALIDATED = "SEGMENT_NOT_VALIDATED"
    INVALID_ARTIFACT = "INVALID_ARTIFACT"
    DEPENDENCY_MISMATCH = "DEPENDENCY_MISMATCH"
    AS_OF_BEFORE_APPROVAL = "AS_OF_BEFORE_APPROVAL"
    INVALID_PREDICTION = "INVALID_PREDICTION"
    NO_ELIGIBLE_DATA = "NO_ELIGIBLE_DATA"
    INCOMPATIBLE_CONTEXT = "INCOMPATIBLE_CONTEXT"


class PromotionStatus(StrEnum):
    NOT_TRAINED = "NOT_TRAINED"
    EVALUATED = "EVALUATED"
    BASELINE_WINNER = "BASELINE_WINNER"
    CANDIDATE_WINNER = "CANDIDATE_WINNER"
    CHAMPION = "CHAMPION"
    REJECTED = "REJECTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    RIGHTS_BLOCKED = "RIGHTS_BLOCKED"


Purpose = Literal["PRODUCTION", "TEST_ONLY"]
SegmentStatus = Literal["SUPPORTED", "SPARSE", "OUT_OF_DOMAIN", "NOT_VALIDATED"]
IntervalStatus = Literal["CALIBRATED", "POINT_ONLY", "NOT_CALIBRATED", "UNAVAILABLE"]
ModelKind = Literal[
    "LAST_FIXTURE", "TRAILING_MEDIAN", "SEASONAL_MEDIAN", "RIDGE", "GRADIENT_BOOSTING"
]


class RouteRateForecastRequest(RouteRateReadinessRequest):
    """A fixing window is the forecast target; it is not a fixing recommendation."""


class ForecastSegment(PlanningModel):
    origin_location_id: str = Field(min_length=1)
    destination_location_id: str = Field(min_length=1)
    route_definition_version: str = Field(min_length=1)
    vessel_class: PlanningVesselClass
    commodity: CommodityType

    def key(self) -> str:
        return "|".join(
            (
                self.origin_location_id,
                self.destination_location_id,
                self.route_definition_version,
                self.vessel_class,
                self.commodity,
            )
        )


class RouteRateScope(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    scope_id: str = Field(min_length=1)
    strategy: Literal["SEGMENTED", "POOLED"]
    segments: tuple[ForecastSegment, ...] = Field(min_length=1)
    commercial_basis: CommercialRateBasis
    quantity_basis: Literal["WET_METRIC_TONNE", "DRY_METRIC_TONNE"]
    minimum_cargo_mt: float = Field(gt=0)
    maximum_cargo_mt: float = Field(gt=0)
    minimum_fixing_horizon_days: int = Field(ge=0)
    maximum_fixing_horizon_days: int = Field(ge=0)
    maximum_fixing_window_days: Literal[0] = 0
    minimum_laycan_lead_days: int = Field(ge=0)
    maximum_laycan_lead_days: int = Field(ge=0)
    maximum_laycan_width_days: int = Field(ge=0)
    training_start: date
    training_end: date
    minimum_training_observations: int = Field(ge=2)
    minimum_segment_observations: int = Field(ge=2)
    minimum_segment_test_observations: int = Field(ge=2)
    target: Literal["FIXTURE_RATE"] = "FIXTURE_RATE"
    target_unit: Literal["USD_PER_MT"] = "USD_PER_MT"

    @model_validator(mode="after")
    def ordered(self) -> "RouteRateScope":
        if (
            self.minimum_cargo_mt > self.maximum_cargo_mt
            or self.minimum_fixing_horizon_days > self.maximum_fixing_horizon_days
            or self.minimum_laycan_lead_days > self.maximum_laycan_lead_days
            or self.training_start > self.training_end
            or len({s.key() for s in self.segments}) != len(self.segments)
            or (self.strategy == "SEGMENTED" and len(self.segments) != 1)
        ):
            raise ValueError("Invalid or duplicated scope bounds.")
        return self


class HistoricalPlanningContext(PlanningModel):
    fixture_group_id: str = Field(min_length=1)
    request: RouteRateForecastRequest
    feature_available_at: AwareDatetime
    evidence_reference: str = Field(min_length=1)
    is_synthetic: StrictBool


class SignalObservation(PlanningModel):
    """Optional source adapter record. Values keep source units, never become targets."""

    signal_id: str = Field(min_length=1)
    kind: Literal[
        "MARKET_INDEX",
        "BUNKER",
        "COMMODITY",
        "CONGESTION",
        "VESSEL_AVAILABILITY",
        "MACRO",
        "DISTANCE",
    ]
    series: str = Field(min_length=1)
    value: float
    unit: str = Field(min_length=1)
    observed_at: AwareDatetime
    feature_available_at: AwareDatetime
    valid_to: AwareDatetime
    evidence_reference: str = Field(min_length=1)
    vessel_class: PlanningVesselClass | None
    origin_location_id: str | None
    destination_location_id: str | None
    allowed_uses: tuple[Literal["TRAINING", "RESEARCH", "OPERATIONAL_INFERENCE"], ...]
    rights_valid_from: AwareDatetime
    rights_valid_to: AwareDatetime
    is_synthetic: StrictBool

    @model_validator(mode="after")
    def chronology(self) -> "SignalObservation":
        if (
            self.observed_at > self.feature_available_at
            or self.valid_to <= self.observed_at
            or self.rights_valid_from >= self.rights_valid_to
        ):
            raise ValueError("Invalid signal chronology.")
        if self.kind == "MARKET_INDEX" and (
            self.series not in ("HSI", "SI", "PI", "CI") or self.unit != "INDEX_POINTS"
        ):
            raise ValueError("Market indices retain their named series and INDEX_POINTS units.")
        if self.kind == "DISTANCE" and self.unit != "NAUTICAL_MILE":
            raise ValueError("Distance must have explicit NAUTICAL_MILE evidence.")
        if self.kind == "DISTANCE" and (
            self.origin_location_id is None
            or self.destination_location_id is None
            or self.value <= 0
        ):
            raise ValueError("Distance evidence must name both route endpoints and be positive.")
        return self


class OptionalFeatureSpec(PlanningModel):
    kind: Literal["BUNKER", "COMMODITY", "CONGESTION", "VESSEL_AVAILABILITY", "MACRO", "DISTANCE"]
    series: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    required: bool = False


class FeatureConfig(PlanningModel):
    version: Literal["route-rate-pit-1.0"] = "route-rate-pit-1.0"
    trailing_days: int = Field(default=120, ge=1)
    maximum_history_age_days: int = Field(default=120, ge=1)
    minimum_history_count: int = Field(default=3, ge=1)
    use_market_index: bool = False
    market_index_required: bool = False
    optional_features: tuple[OptionalFeatureSpec, ...] = ()

    @model_validator(mode="after")
    def feature_identity(self) -> "FeatureConfig":
        keys = [(s.kind, s.series) for s in self.optional_features]
        if len(keys) != len(set(keys)) or (
            self.market_index_required and not self.use_market_index
        ):
            raise ValueError("Duplicate feature or required disabled market index.")
        return self


class TemporalSplitConfig(PlanningModel):
    minimum_training_days: int = Field(ge=1)
    training_window_days: int | None = Field(default=None, ge=1)
    validation_days: int = Field(ge=1)
    validation_folds: int = Field(ge=1)
    calibration_days: int = Field(ge=1)
    final_test_days: int = Field(ge=1)
    embargo_days: int = Field(ge=0)
    evaluation_end: date

    @model_validator(mode="after")
    def window(self) -> "TemporalSplitConfig":
        if (
            self.training_window_days is not None
            and self.training_window_days < self.minimum_training_days
        ):
            raise ValueError("Sliding window is shorter than minimum training window.")
        return self


class CandidateSpec(PlanningModel):
    candidate_id: str = Field(min_length=1)
    kind: ModelKind
    role: Literal["BASELINE", "CANDIDATE"]
    ridge_alpha: float = Field(default=10, gt=0)
    estimators: int = Field(default=60, ge=1, le=1000)
    max_depth: int = Field(default=2, ge=1, le=10)
    learning_rate: float = Field(default=0.05, gt=0, le=1)
    minimum_leaf: int = Field(default=5, ge=1)
    maximum_age_days: int = Field(default=120, ge=1)
    trailing_days: int = Field(default=120, ge=1)
    minimum_support: int = Field(default=3, ge=1)


class PromotionPolicy(PlanningModel):
    version: Literal["route-rate-promotion-1.0"] = "route-rate-promotion-1.0"
    material_mae_improvement_fraction: float = Field(default=0.02, gt=0, lt=1)
    maximum_segment_degradation_fraction: float = Field(default=0.05, ge=0)
    minimum_validation_observations: int = Field(default=20, ge=2)
    minimum_test_observations: int = Field(default=20, ge=2)
    minimum_calibration_observations: int = Field(default=20, ge=5)
    minimum_interval_segment_observations: int = Field(default=5, ge=2)
    minimum_interval_coverage: float = Field(default=0.70, gt=0, le=0.8)
    maximum_interval_width_fraction: float = Field(default=1.0, gt=0)


class ExclusionCount(PlanningModel):
    reason: str
    count: int = Field(ge=0)


class FoldManifest(PlanningModel):
    fold_id: str
    role: Literal["VALIDATION", "CALIBRATION", "FINAL_TEST"]
    training_start: AwareDatetime
    training_cutoff: AwareDatetime
    evaluation_start: AwareDatetime
    evaluation_end: AwareDatetime
    training_groups: tuple[str, ...]
    evaluation_groups: tuple[str, ...]
    training_fixture_count: int = Field(ge=0)
    evaluation_fixture_count: int = Field(ge=0)
    excluded_unavailable_label_count: int = Field(ge=0)
    excluded_forecast_origin_count: int = Field(ge=0)
    excluded_overlap_count: int
    dataset_fingerprint: str
    scope_id: str


class ErrorMetrics(PlanningModel):
    sample_count: int
    mae_usd_per_mt: float | None
    rmse_usd_per_mt: float | None
    median_absolute_error_usd_per_mt: float | None
    mape_fraction: float | None
    directional_agreement_fraction: float | None
    directional_sample_count: int


class QuantileMetrics(PlanningModel):
    sample_count: int
    pinball_p10: float | None
    pinball_p50: float | None
    pinball_p90: float | None
    coverage_p10_p90: float | None
    mean_width_usd_per_mt: float | None


class SegmentMetrics(PlanningModel):
    segment_key: str
    status: SegmentStatus
    training_count: int
    unique_fixture_count: int = Field(ge=0)
    metrics: ErrorMetrics
    quantile_metrics: QuantileMetrics | None = None


class ModelEvaluation(PlanningModel):
    candidate_id: str
    role: Literal["BASELINE", "CANDIDATE"]
    complete: bool
    unique_fixture_count: int = Field(ge=0)
    metrics: ErrorMetrics
    segments: tuple[SegmentMetrics, ...]


class CalibrationResult(PlanningModel):
    method: Literal["HELD_OUT_CONFORMALIZED_QUANTILE_REGRESSION"] = (
        "HELD_OUT_CONFORMALIZED_QUANTILE_REGRESSION"
    )
    status: IntervalStatus
    correction_usd_per_mt: float | None = Field(ge=0)
    sample_count: int
    nominal_coverage: float = Field(default=0.8, ge=0.8, le=0.8)
    metrics: QuantileMetrics
    reasons: tuple[str, ...]

    @model_validator(mode="after")
    def correction_requires_calibration(self) -> "CalibrationResult":
        if (self.status == "CALIBRATED") != (self.correction_usd_per_mt is not None):
            raise ValueError("Only calibrated intervals may carry a correction.")
        return self


class ValidationReport(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    claims_boundary: Literal["SYNTHETIC_PIPELINE_VALIDATION_ONLY", "GOVERNED_FIXTURE_EVALUATION"]
    purpose: Purpose
    dataset_id: str
    dataset_fingerprint: str
    scope: RouteRateScope
    feature_config: FeatureConfig
    split_config: TemporalSplitConfig
    policy: PromotionPolicy
    candidates: tuple[CandidateSpec, ...]
    folds: tuple[FoldManifest, ...]
    validation: tuple[ModelEvaluation, ...]
    selected_before_final_test: str | None
    strongest_baseline: str | None
    selection_fingerprint: str
    final_test: tuple[ModelEvaluation, ...]
    calibration: CalibrationResult
    final_quantile_metrics: QuantileMetrics
    promotion_status: PromotionStatus
    production_approved: bool
    promotion_reasons: tuple[str, ...]
    exclusions: tuple[ExclusionCount, ...]
    random_seed: int
    final_test_used_for_tuning: Literal[False] = False

    @model_validator(mode="after")
    def claims_and_approval(self) -> "ValidationReport":
        synthetic = self.purpose == "TEST_ONLY"
        if synthetic != (self.claims_boundary == "SYNTHETIC_PIPELINE_VALIDATION_ONLY"):
            raise ValueError("Claims boundary must match the evaluation purpose.")
        if synthetic and (
            self.production_approved or self.promotion_status == PromotionStatus.CHAMPION
        ):
            raise ValueError("Test artifacts cannot be production champions.")
        if self.production_approved and (
            self.promotion_status not in (PromotionStatus.CHAMPION, PromotionStatus.BASELINE_WINNER)
            or not self.final_test
            or self.selected_before_final_test is None
        ):
            raise ValueError("Approval requires a frozen winner and completed final evaluation.")
        return self


class SegmentSupport(PlanningModel):
    segment_key: str
    status: SegmentStatus
    training_count: int
    test_count: int
    minimum_cargo_mt: float | None
    maximum_cargo_mt: float | None
    minimum_fixing_horizon_days: int | None
    maximum_fixing_horizon_days: int | None
    minimum_laycan_lead_days: int | None
    maximum_laycan_lead_days: int | None
    maximum_laycan_width_days: int | None


class ForecastEvidence(PlanningModel):
    dataset_fingerprint: str
    artifact_semantic_hash: str
    evaluation_fingerprint: str
    feature_fingerprint: str
    history_fixture_groups: tuple[str, ...]
    claims_boundary: Literal["SYNTHETIC_PIPELINE_VALIDATION_ONLY", "GOVERNED_FIXTURE_EVALUATION"]


class RouteRateForecastResult(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    status: Literal["FORECAST", "MODEL_REQUIRED", "UNAVAILABLE", "OUT_OF_SCOPE", "RIGHTS_BLOCKED"]
    forecast_id: str
    request: RouteRateForecastRequest
    point_estimate_usd_per_mt: float | None = Field(default=None, gt=0)
    point_estimator: Literal["MEAN", "MEDIAN"] | None = None
    p10_usd_per_mt: float | None = Field(default=None, gt=0)
    p50_usd_per_mt: float | None = Field(default=None, gt=0)
    p90_usd_per_mt: float | None = Field(default=None, gt=0)
    interval_status: IntervalStatus = "UNAVAILABLE"
    interval_reason: str
    model_id: str | None = None
    model_version: str | None = None
    dataset_id: str | None = None
    training_cutoff: AwareDatetime | None = None
    feature_set_version: str | None = None
    segment_support_status: SegmentStatus
    observation_support: int
    ood_warnings: tuple[str, ...]
    rights_status: Literal["CLEARED", "TEST_ONLY", "BLOCKED", "UNKNOWN"]
    blocked_reasons: tuple[ForecastBlock, ...]
    evidence: ForecastEvidence | None = None

    @model_validator(mode="after")
    def honest_numbers(self) -> "RouteRateForecastResult":
        quantiles = (self.p10_usd_per_mt, self.p50_usd_per_mt, self.p90_usd_per_mt)
        if self.status != "FORECAST" and any(
            v is not None for v in (self.point_estimate_usd_per_mt, *quantiles)
        ):
            raise ValueError("Unavailable forecasts cannot contain numbers.")
        if self.status == "FORECAST" and (
            self.point_estimate_usd_per_mt is None or self.evidence is None
        ):
            raise ValueError("Forecast needs a positive point and evidence.")
        if self.interval_status == "CALIBRATED":
            if (
                self.p10_usd_per_mt is None
                or self.p50_usd_per_mt is None
                or self.p90_usd_per_mt is None
                or not self.p10_usd_per_mt <= self.p50_usd_per_mt <= self.p90_usd_per_mt
            ):
                raise ValueError("Calibrated quantiles must be complete and ordered.")
        elif any(v is not None for v in quantiles):
            raise ValueError("Uncalibrated intervals must be null.")
        return self
