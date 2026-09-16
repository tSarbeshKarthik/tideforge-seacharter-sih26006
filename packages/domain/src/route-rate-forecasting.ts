/** Route-rate forecasting v1. All point/error/interval amounts retain USD/MT. */
import type { CommodityType } from "./index";
import type {
  CommercialRateBasis, PlanningVesselClass, QuantityBasis, RouteRateReadinessRequest,
} from "./route-rate";

export type RouteRateForecastRequest = RouteRateReadinessRequest;
export type RouteRatePurpose = "PRODUCTION" | "TEST_ONLY";
export type RouteRatePromotionStatus = "NOT_TRAINED" | "EVALUATED" | "BASELINE_WINNER" |
  "CANDIDATE_WINNER" | "CHAMPION" | "REJECTED" | "INSUFFICIENT_EVIDENCE" | "RIGHTS_BLOCKED";
export type RouteRateSegmentStatus = "SUPPORTED" | "SPARSE" | "OUT_OF_DOMAIN" | "NOT_VALIDATED";
export type RouteRateIntervalStatus = "CALIBRATED" | "POINT_ONLY" | "NOT_CALIBRATED" | "UNAVAILABLE";
export type RouteRateModelKind = "LAST_FIXTURE" | "TRAILING_MEDIAN" | "SEASONAL_MEDIAN" |
  "RIDGE" | "GRADIENT_BOOSTING";
export type RouteRateForecastBlock = "MODEL_REQUIRED" | "OUT_OF_SCOPE" | "RIGHTS_BLOCKED" |
  "SYNTHETIC_PRODUCTION_PROHIBITED" | "FUTURE_LABEL" | "FUTURE_FEATURE" | "MISSING_FEATURE" |
  "STALE_HISTORY" | "INSUFFICIENT_SUPPORT" | "SEGMENT_NOT_VALIDATED" | "INVALID_ARTIFACT" |
  "DEPENDENCY_MISMATCH" | "AS_OF_BEFORE_APPROVAL" | "INVALID_PREDICTION" | "NO_ELIGIBLE_DATA" |
  "INCOMPATIBLE_CONTEXT";
export type RouteRateClaimsBoundary = "SYNTHETIC_PIPELINE_VALIDATION_ONLY" | "GOVERNED_FIXTURE_EVALUATION";

export interface RouteRateForecastSegment {
  origin_location_id: string;
  destination_location_id: string;
  route_definition_version: string;
  vessel_class: PlanningVesselClass;
  commodity: CommodityType;
}
export interface RouteRateScope {
  schema_version: "1.0";
  scope_id: string;
  strategy: "SEGMENTED" | "POOLED";
  segments: RouteRateForecastSegment[];
  commercial_basis: CommercialRateBasis;
  quantity_basis: QuantityBasis;
  minimum_cargo_mt: number;
  maximum_cargo_mt: number;
  minimum_fixing_horizon_days: number;
  maximum_fixing_horizon_days: number;
  maximum_fixing_window_days: 0;
  minimum_laycan_lead_days: number;
  maximum_laycan_lead_days: number;
  maximum_laycan_width_days: number;
  training_start: string;
  training_end: string;
  minimum_training_observations: number;
  minimum_segment_observations: number;
  minimum_segment_test_observations: number;
  target: "FIXTURE_RATE";
  target_unit: "USD_PER_MT";
}
export interface RouteRateSegmentSupport {
  segment_key: string;
  status: RouteRateSegmentStatus;
  training_count: number;
  test_count: number;
  minimum_cargo_mt: number | null;
  maximum_cargo_mt: number | null;
  minimum_fixing_horizon_days: number | null;
  maximum_fixing_horizon_days: number | null;
  minimum_laycan_lead_days: number | null;
  maximum_laycan_lead_days: number | null;
  maximum_laycan_width_days: number | null;
}
export interface RouteRateForecastEvidence {
  dataset_fingerprint: string;
  artifact_semantic_hash: string;
  evaluation_fingerprint: string;
  feature_fingerprint: string;
  history_fixture_groups: string[];
  claims_boundary: RouteRateClaimsBoundary;
}
export interface RouteRateForecastResult {
  schema_version: "1.0";
  status: "FORECAST" | "MODEL_REQUIRED" | "UNAVAILABLE" | "OUT_OF_SCOPE" | "RIGHTS_BLOCKED";
  forecast_id: string;
  request: RouteRateForecastRequest;
  point_estimate_usd_per_mt: number | null;
  point_estimator: "MEAN" | "MEDIAN" | null;
  p10_usd_per_mt: number | null;
  p50_usd_per_mt: number | null;
  p90_usd_per_mt: number | null;
  interval_status: RouteRateIntervalStatus;
  interval_reason: string;
  model_id: string | null;
  model_version: string | null;
  dataset_id: string | null;
  training_cutoff: string | null;
  feature_set_version: string | null;
  segment_support_status: RouteRateSegmentStatus;
  observation_support: number;
  ood_warnings: string[];
  rights_status: "CLEARED" | "TEST_ONLY" | "BLOCKED" | "UNKNOWN";
  blocked_reasons: RouteRateForecastBlock[];
  evidence: RouteRateForecastEvidence | null;
}
export interface RouteRateOptionalFeatureSpec {
  kind: "BUNKER" | "COMMODITY" | "CONGESTION" | "VESSEL_AVAILABILITY" | "MACRO" | "DISTANCE";
  series: string;
  unit: string;
  required: boolean;
}
export interface RouteRateFeatureConfig {
  version: "route-rate-pit-1.0";
  trailing_days: number;
  maximum_history_age_days: number;
  minimum_history_count: number;
  use_market_index: boolean;
  market_index_required: boolean;
  optional_features: RouteRateOptionalFeatureSpec[];
}
export interface RouteRateTemporalSplitConfig {
  minimum_training_days: number;
  training_window_days: number | null;
  validation_days: number;
  validation_folds: number;
  calibration_days: number;
  final_test_days: number;
  embargo_days: number;
  evaluation_end: string;
}
export interface RouteRateCandidateSpec {
  candidate_id: string;
  kind: RouteRateModelKind;
  role: "BASELINE" | "CANDIDATE";
  ridge_alpha: number;
  estimators: number;
  max_depth: number;
  learning_rate: number;
  minimum_leaf: number;
  maximum_age_days: number;
  trailing_days: number;
  minimum_support: number;
}
export interface RouteRatePromotionPolicy {
  version: "route-rate-promotion-1.0";
  material_mae_improvement_fraction: number;
  maximum_segment_degradation_fraction: number;
  minimum_validation_observations: number;
  minimum_test_observations: number;
  minimum_calibration_observations: number;
  minimum_interval_segment_observations: number;
  minimum_interval_coverage: number;
  maximum_interval_width_fraction: number;
}
export interface RouteRateFoldManifest {
  fold_id: string;
  role: "VALIDATION" | "CALIBRATION" | "FINAL_TEST";
  training_start: string;
  training_cutoff: string;
  evaluation_start: string;
  evaluation_end: string;
  training_groups: string[];
  evaluation_groups: string[];
  training_fixture_count: number;
  evaluation_fixture_count: number;
  excluded_unavailable_label_count: number;
  excluded_forecast_origin_count: number;
  excluded_overlap_count: number;
  dataset_fingerprint: string;
  scope_id: string;
}
export interface RouteRateErrorMetrics {
  sample_count: number;
  mae_usd_per_mt: number | null;
  rmse_usd_per_mt: number | null;
  median_absolute_error_usd_per_mt: number | null;
  mape_fraction: number | null;
  directional_agreement_fraction: number | null;
  directional_sample_count: number;
}
export interface RouteRateQuantileMetrics {
  sample_count: number;
  pinball_p10: number | null;
  pinball_p50: number | null;
  pinball_p90: number | null;
  coverage_p10_p90: number | null;
  mean_width_usd_per_mt: number | null;
}
export interface RouteRateSegmentMetrics {
  segment_key: string;
  status: RouteRateSegmentStatus;
  training_count: number;
  unique_fixture_count: number;
  metrics: RouteRateErrorMetrics;
  quantile_metrics: RouteRateQuantileMetrics | null;
}
export interface RouteRateModelEvaluation {
  candidate_id: string;
  role: "BASELINE" | "CANDIDATE";
  complete: boolean;
  unique_fixture_count: number;
  metrics: RouteRateErrorMetrics;
  segments: RouteRateSegmentMetrics[];
}
export interface RouteRateCalibrationResult {
  method: "HELD_OUT_CONFORMALIZED_QUANTILE_REGRESSION";
  status: RouteRateIntervalStatus;
  correction_usd_per_mt: number | null;
  sample_count: number;
  nominal_coverage: number;
  metrics: RouteRateQuantileMetrics;
  reasons: string[];
}
export interface RouteRateValidationReport {
  schema_version: "1.0";
  claims_boundary: RouteRateClaimsBoundary;
  purpose: RouteRatePurpose;
  dataset_id: string;
  dataset_fingerprint: string;
  scope: RouteRateScope;
  feature_config: RouteRateFeatureConfig;
  split_config: RouteRateTemporalSplitConfig;
  policy: RouteRatePromotionPolicy;
  candidates: RouteRateCandidateSpec[];
  folds: RouteRateFoldManifest[];
  validation: RouteRateModelEvaluation[];
  selected_before_final_test: string | null;
  strongest_baseline: string | null;
  selection_fingerprint: string;
  final_test: RouteRateModelEvaluation[];
  calibration: RouteRateCalibrationResult;
  final_quantile_metrics: RouteRateQuantileMetrics;
  promotion_status: RouteRatePromotionStatus;
  production_approved: boolean;
  promotion_reasons: string[];
  exclusions: { reason: string; count: number }[];
  random_seed: number;
  final_test_used_for_tuning: false;
}
