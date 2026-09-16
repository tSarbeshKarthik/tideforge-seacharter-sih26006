/**
 * TideForge — Shared TypeScript Domain Types
 * SIH2026 · SIH26006 · Ministry of Steel
 *
 * These types mirror the Python domain models in services/intelligence/domain/.
 * They are used by the frontend (apps/web) for API response typing.
 *
 * IMPORTANT: These types must stay in sync with the Python Pydantic models.
 * Any change to the Python models must be reflected here.
 */

// ── Enums ────────────────────────────────────────────────────────────────────

export * from "./route-rate";
export * from "./procurement";
export * from "./route-rate-forecasting";

export type FeasibilityStatus = "FEASIBLE" | "CONDITIONAL" | "REJECTED" | "UNKNOWN";

export type DecisionRecommendation = "FIX" | "WAIT" | "PARTIAL_FIX";

export type RiskProfile = "COST_FOCUSED" | "BALANCED" | "SUPPLY_SECURITY";

export type ProvenanceQuality =
  | "AUTHORITATIVE"
  | "PUBLIC_THIRD_PARTY"
  | "LICENSED"
  | "ENTERPRISE"
  | "SYNTHETIC"
  | "UNKNOWN";

export type ContractStructure = "SPOT" | "COA" | "TIME_CHARTER" | "BAREBOAT";

export type VesselSizeClass =
  | "HANDYSIZE"
  | "HANDYMAX"
  | "SUPRAMAX"
  | "ULTRAMAX"
  | "PANAMAX"
  | "KAMSARMAX"
  | "CAPESIZE"
  | "NEWCASTLEMAX"
  | "VLOC";

export type Currency = "USD" | "INR" | "AUD" | "ZAR" | "BRL";

export type CommodityType =
  | "COKING_COAL"
  | "PCI_COAL"
  | "THERMAL_COAL"
  | "IRON_ORE_FINES"
  | "IRON_ORE_PELLETS"
  | "LIMESTONE"
  | "DOLOMITE";

export type HandlingClassification =
  | "MECHANISED"
  | "NON_MECHANISED"
  | "PIPELINE"
  | "MOBILE_CRANE"
  | "UNKNOWN";

export type BerthConditionCode =
  | "HIGH_TIDE_BERTHING"
  | "HIGH_TIDE_SAILING"
  | "HIGH_TIDE_DRAFT_ALLOWANCE"
  | "OPERATIONAL_RESTRICTION";

export type FeasibilityCheckName =
  | "COMMODITY"
  | "LOA"
  | "BEAM"
  | "DRAFT"
  | "DESIGN_VESSEL_TONNAGE"
  | "OPERATIONAL_CONDITION"
  | "DWT_REFERENCE"
  | "TIDE"
  | "PILOTAGE"
  | "ADJACENT_BERTH";

export type PortSourceLayer =
  | "STATIC_BERTH_REFERENCE"
  | "CURRENT_OPERATIONAL_RESTRICTION"
  | "OPERATIONAL_CARGO_EVIDENCE"
  | "PORT_IDENTITY_REFERENCE";

export type OperationalConditionType =
  | "TIDE_REQUIREMENT"
  | "TWO_PILOTS"
  | "NIGHT_TWO_PILOTS"
  | "ADJACENT_BERTH_CLEARANCE"
  | "ADJACENT_CAPESIZE_LOA"
  | "CASE_BY_CASE_HIGHER_DRAFT";

export type MovementPeriod = "DAY" | "NIGHT";

export type ReferencePointSemantic =
  | "PORT_REFERENCE_POINT"
  | "TERMINAL_REFERENCE_POINT"
  | "PILOT_BOARDING_REFERENCE"
  | "PORT_LEVEL_MARITIME_REFERENCE";

export type DepthSemantic =
  | "BERTH_DESIGN_DEPTH"
  | "CHANNEL_DEPTH_AT_BERTH"
  | "NON_CHANNEL_MANOEUVRING_DEPTH";

export type TonnageConstraintSemantic = "DESIGN_VESSEL_MAXIMUM";

export type LoadingRateSemantic = "PUBLISHED_EQUIPMENT_LOADING_RATE";

// ── Provenance ────────────────────────────────────────────────────────────────

export interface Provenance {
  source_name: string | null;
  source_url: string | null;
  publisher: string | null;
  retrieved_at: string | null; // ISO 8601 UTC
  effective_date: string | null; // ISO 8601 date
  license_class: string | null;
  quality_class: ProvenanceQuality;
  is_synthetic: boolean;
  notes: string | null;
}

// ── Health API ────────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: "ok" | "degraded" | "error";
  service: string;
  version: string;
  phase: string;
  timestamp: string;
  engines_implemented: {
    forecasting: boolean;
    feasibility: boolean;
    voyage: boolean;
    simulation: boolean;
    optimization: boolean;
    decision: boolean;
  };
}

// ── Domain Entities (API shapes) ──────────────────────────────────────────────

export interface Port {
  id: string;
  un_locode: string;
  name: string;
  country_iso2: string;
  latitude: number;
  longitude: number;
  max_draft_metres: number | null;
  max_loa_metres: number | null;
  max_beam_metres: number | null;
  max_dwt_tonnes: number | null;
  provenance: Provenance;
  notes: string | null;
}

export interface Vessel {
  id: string;
  imo_number: string | null;
  name: string;
  size_class: VesselSizeClass;
  deadweight_tonnes: number | null;
  loa_metres: number | null;
  beam_metres: number | null;
  draft_laden_metres: number | null;
  speed_laden_knots: number | null;
  fuel_consumption_mt_per_day: number | null;
  flag_iso2: string | null;
  provenance: Provenance;
  notes: string | null;
}

export interface VesselInput {
  id?: string;
  imo_number?: string | null;
  name: string;
  size_class: VesselSizeClass;
  deadweight_tonnes?: number | null;
  loa_metres?: number | null;
  beam_metres?: number | null;
  draft_laden_metres?: number | null;
  speed_laden_knots?: number | null;
  fuel_consumption_mt_per_day?: number | null;
  flag_iso2?: string | null;
  provenance?: Provenance;
  notes?: string | null;
}

export interface ReferenceSource {
  source_title: string;
  source_url: string;
  document_title: string | null;
  document_url: string | null;
  source_updated_date: string | null;
  retrieved_at: string;
  content_sha256: string;
  content_scope: string;
  provenance: Provenance;
}

export interface BerthCondition {
  code: BerthConditionCode;
  source_text: string;
  activation_above_draft_metres: number | null;
  activation_at_or_above_draft_metres: number | null;
  conditional_max_draft_metres: number | null;
  always_requires_confirmation: boolean;
}

export interface BerthReference {
  berth_id: string;
  source_sequence: number;
  source_berth_name: string;
  canonical_name: string;
  source_commodity: string;
  normalized_commodities: CommodityType[];
  max_loa_metres: number | null;
  max_beam_metres: number | null;
  max_draft_metres: number | null;
  source_handling: string | null;
  handling_classification: HandlingClassification;
  source_remarks: string | null;
  conditions: BerthCondition[];
  provenance: Provenance;
}

export interface PortReferenceSnapshot {
  schema_version: "1.0";
  reference_id: string;
  port_name: "Paradip Port Authority";
  provider: string;
  provider_version: string;
  parser_version: string;
  created_at: string;
  record_count: number;
  source: ReferenceSource;
  related_sources: ReferenceSource[];
  berths: BerthReference[];
}

export interface FeasibilityCheck {
  check: FeasibilityCheckName;
  status: FeasibilityStatus;
  reason_code: string;
  reason: string;
  actual_value: number | string | null;
  limit_value: number | string | null;
}

export interface VesselBerthFeasibilityRequest {
  vessel: VesselInput;
  commodity: CommodityType;
  berth_id: string;
  reference_id?: string | null;
}

export interface VesselBerthFeasibilityResult {
  reference_id: string;
  berth_id: string;
  overall_status: FeasibilityStatus;
  checks: FeasibilityCheck[];
  conditions: BerthCondition[];
  reasons: string[];
  source_provenance: Provenance;
}

export interface AuthoritativePortIdentityReference {
  port_id: string;
  canonical_name: string;
  authority_name: string;
  region: string;
  country_iso2: string;
  reference_point: GeographicReferencePoint | null;
  provenance: Provenance;
}

export interface BerthLimitReference {
  max_loa_metres: number | null;
  max_beam_metres: number | null;
  max_draft_metres: number | null;
  reference_dwt_tonnes: number | null;
  is_hard_max_dwt: boolean;
  tide_requirement_metres: number | null;
  source_loa_text: string | null;
  source_beam_text: string | null;
  source_draft_text: string | null;
  source_dwt_text: string | null;
}

export interface AuthoritativeBerthReference {
  berth_id: string;
  source_sequence: number;
  source_berth_name: string;
  canonical_name: string;
  harbour_group: string;
  source_cargo: string;
  normalized_commodities: CommodityType[];
  source_equipment: string | null;
  handling_classification: HandlingClassification;
  static_limits: BerthLimitReference;
  source_remarks: string | null;
  provenance: Provenance;
}

export interface OperationalCondition {
  condition_id: string;
  condition_type: OperationalConditionType;
  source_text: string;
  adjacent_berth_code: string | null;
  minimum_clearance_metres: number | null;
  capesize_adjacent_max_loa_metres: number | null;
  loa_trigger_above_metres: number | null;
  beam_trigger_above_metres: number | null;
  dwt_trigger_above_tonnes: number | null;
  movement_period: MovementPeriod | null;
  always_requires_authority_confirmation: boolean;
  provenance: Provenance;
}

export interface OperationalRestrictionOverlay {
  overlay_id: string;
  berth_id: string;
  source_berth_name: string;
  source_layer: "CURRENT_OPERATIONAL_RESTRICTION";
  current_limits: BerthLimitReference;
  conditions: OperationalCondition[];
  provenance: Provenance;
}

export interface PortCargoEvidence {
  evidence_id: string;
  berth_id: string;
  source_cargo_term: string;
  normalized_commodity: CommodityType;
  source_context: string;
  source_layer: "OPERATIONAL_CARGO_EVIDENCE";
  provenance: Provenance;
}

export interface AuthoritativePortSnapshot {
  schema_version: "2.0";
  reference_id: string;
  provider: string;
  provider_version: string;
  parser_version: string;
  created_at: string;
  record_count: number;
  port: AuthoritativePortIdentityReference;
  static_source: ReferenceSource;
  related_sources: ReferenceSource[];
  berths: AuthoritativeBerthReference[];
  operational_overlays: OperationalRestrictionOverlay[];
  cargo_evidence: PortCargoEvidence[];
}

export interface AdjacentBerthContext {
  berth_code: string;
  occupied: boolean;
  vessel_loa_metres?: number | null;
  vessel_size_class?: VesselSizeClass | null;
  clearance_metres?: number | null;
}

export interface BerthOperationalContext {
  movement_period?: MovementPeriod | null;
  tide_requirement_confirmed?: boolean | null;
  two_pilots_confirmed?: boolean | null;
  adjacent_berths?: AdjacentBerthContext[];
}

export interface AuthoritativePortBerthFeasibilityRequest {
  port_id: string;
  berth_id: string;
  vessel: VesselInput;
  commodity: CommodityType;
  operational_context?: BerthOperationalContext;
  reference_id?: string | null;
}

export interface AppliedConstraintSource {
  field: string;
  value: number;
  source_layer: PortSourceLayer;
  source_title: string;
}

export interface AuthoritativePortBerthFeasibilityResult {
  reference_id: string;
  port_id: string;
  berth_id: string;
  overall_status: FeasibilityStatus;
  checks: FeasibilityCheck[];
  conditions: OperationalCondition[];
  applied_constraints: AppliedConstraintSource[];
  reasons: string[];
  source_provenance: Provenance;
}

export interface GeographicReferencePoint {
  semantic: ReferencePointSemantic;
  latitude: number;
  longitude: number;
  source_description: string;
  provenance: Provenance;
}

export interface PortIdentityReference {
  port_id: "PORT-HAY-POINT";
  canonical_name: "Port of Hay Point";
  region: "Queensland";
  country_iso2: "AU";
  reference_point: GeographicReferencePoint | null;
  provenance: Provenance;
}

export interface TerminalIdentityReference {
  terminal_id: "DBCT";
  port_id: "PORT-HAY-POINT";
  canonical_name: "Dalrymple Bay Coal Terminal";
  source_commodity_terms: string[];
  normalized_commodities: CommodityType[];
  provenance: Provenance;
}

export interface DbctBerthReference {
  berth_id: string;
  source_berth_name: string;
  canonical_name: string;
  berth_design_depth_metres: number;
  depth_datum: "LAT";
  depth_semantic: "BERTH_DESIGN_DEPTH";
  max_admissible_vessel_draft_metres: null;
  source_remarks: string | null;
  provenance: Provenance;
}

export interface SharedDepthReference {
  depth_id: string;
  semantic: DepthSemantic;
  source_label: string;
  metres: number;
  datum: "LAT";
  source_minimum_qualifier: boolean;
  applicable_berth_ids: string[];
  is_vessel_draft_limit: false;
  provenance: Provenance;
}

export interface DesignVesselReference {
  semantic: TonnageConstraintSemantic;
  source_label: "Design Vessel Maximum";
  tonnes: number;
  tonnage_basis: "UNSPECIFIED_TONNES";
  applicable_berth_ids: string[];
  is_absolute_legal_dwt_limit: false;
  provenance: Provenance;
}

export interface ShiploaderReference {
  shiploader_id: string;
  source_name: string;
  loading_rate_tonnes_per_hour: number;
  rate_semantic: LoadingRateSemantic;
  applicable_berth_ids: string[];
  is_guaranteed_rate: false;
  is_expected_productivity: false;
  provenance: Provenance;
}

export interface DbctTerminalReferenceSnapshot {
  schema_version: "1.0";
  reference_id: string;
  provider: string;
  provider_version: string;
  parser_version: string;
  created_at: string;
  record_count: number;
  port: PortIdentityReference;
  terminal: TerminalIdentityReference;
  source: ReferenceSource;
  related_sources: ReferenceSource[];
  berths: DbctBerthReference[];
  shared_depth_references: SharedDepthReference[];
  design_vessel_reference: DesignVesselReference;
  shiploaders: ShiploaderReference[];
}

export interface DbctCompatibilityCondition {
  code: string;
  description: string;
  source_semantic: string;
}

export interface DbctVesselCompatibilityRequest {
  vessel: VesselInput;
  commodity: CommodityType;
  berth_id: string;
  reference_id?: string | null;
}

export interface DbctVesselCompatibilityResult {
  reference_id: string;
  port_id: string;
  terminal_id: string;
  berth_id: string;
  overall_status: FeasibilityStatus;
  checks: FeasibilityCheck[];
  conditions: DbctCompatibilityCondition[];
  reasons: string[];
  source_provenance: Provenance;
}

export interface ForecastDistribution {
  id: string;
  created_at: string;
  forecast_horizon_date: string;
  route_code: string | null;
  vessel_size_class: VesselSizeClass;
  currency: Currency;
  p10_usd_per_mt: number;
  p25_usd_per_mt: number;
  p50_usd_per_mt: number;
  p75_usd_per_mt: number;
  p90_usd_per_mt: number;
  model_id: string | null;
  model_rmse_usd_per_mt: number | null;
  provenance: Provenance;
}

// Phase C1 freight forecasting and historical-data readiness contracts.
// These types do not imply that a forecast engine is implemented.

export type FreightMeasureType =
  | "VOYAGE_RATE_USD_PER_TONNE"
  | "TIMECHARTER_USD_PER_DAY"
  | "FIXTURE_RATE_USD_PER_TONNE"
  | "MARKET_INDEX";

export type FreightUnit = "USD_PER_METRIC_TONNE" | "USD_PER_DAY" | "INDEX_POINTS";
export type RouteDefinitionType = "INTERNAL_REFERENCE" | "EXTERNAL_BENCHMARK";
export type LocationType = "PORT" | "REGION" | "COUNTRY";
export type FreightProviderCategory = "ENTERPRISE" | "LICENSED" | "RESEARCH" | "SYNTHETIC";
export type DatasetQualityStatus =
  | "UNASSESSED"
  | "VALIDATED"
  | "VALIDATED_WITH_WARNINGS"
  | "REJECTED";
export type LicenceStatus = "VERIFIED" | "RESTRICTED" | "UNKNOWN";
export type DatasetReadinessStatus = "READY" | "READY_WITH_WARNINGS" | "NOT_READY";
export type DataQualityFlag =
  | "SOURCE_REVISED"
  | "ESTIMATED_VALUE"
  | "PARTIAL_RECORD"
  | "TARGET_LEAKAGE_RISK";
export type EvaluationMode = "CHRONOLOGICAL_HOLDOUT" | "ROLLING_WALK_FORWARD";

export interface FreightLocationReference {
  location_id: string;
  name: string;
  location_type: LocationType;
  country_iso2: string | null;
}

export interface FreightRoute {
  schema_version: "1.0";
  route_id: string;
  name: string;
  definition_type: RouteDefinitionType;
  origin: FreightLocationReference;
  destination: FreightLocationReference;
  commodities: CommodityType[];
  vessel_classes: VesselSizeClass[];
  is_commercial_benchmark: boolean;
  benchmark_provider: string | null;
  notes: string | null;
  provenance: Provenance | null;
}

export interface FreightRouteRegistry {
  schema_version: "1.0";
  routes: FreightRoute[];
}

export interface FreightMarketObservation {
  observation_id: string;
  observed_at: string;
  observation_date: string;
  measure_type: FreightMeasureType;
  value: number;
  unit: FreightUnit;
  currency: Currency | null;
  route_id: string;
  vessel_class: VesselSizeClass | null;
  vessel_imo_number: string | null;
  vessel_name: string | null;
  commodity: CommodityType | null;
  parcel_tonnage: number | null;
  origin_location_id: string | null;
  destination_location_id: string | null;
  fixture_date: string | null;
  laycan_start: string | null;
  laycan_end: string | null;
  provenance: Provenance;
  is_synthetic: boolean;
  quality_flags: DataQualityFlag[];
  notes: string | null;
}

export interface FreightDatasetManifest {
  schema_version: "1.0";
  dataset_id: string;
  dataset_version: string;
  title: string;
  provider_category: FreightProviderCategory;
  provider_name: string;
  licence_class: string | null;
  licence_status: LicenceStatus;
  source_reference: string | null;
  imported_at: string;
  observation_period_start: string | null;
  observation_period_end: string | null;
  observation_count: number;
  measure_types: FreightMeasureType[];
  route_coverage: string[];
  vessel_class_coverage: VesselSizeClass[];
  is_synthetic: boolean;
  content_sha256: string;
  quality_status: DatasetQualityStatus;
  known_limitations: string[];
  provenance: Provenance;
}

export interface DatasetVersionReference {
  dataset_id: string;
  dataset_version: string;
  content_sha256: string;
}

export interface ExternalExplanatoryFeature {
  feature_id: string;
  value: number | string | boolean;
  observed_at: string;
  available_at: string;
  source_version: string;
  provenance: Provenance;
}

export interface ForecastHorizon {
  target_timestamps: string[];
}

export interface FreightForecastRequest {
  contract_version: "1.0";
  target_measure: FreightMeasureType;
  target_unit: FreightUnit;
  target_currency: Currency | null;
  route: FreightRoute;
  vessel_class: VesselSizeClass;
  as_of: string;
  horizon: ForecastHorizon;
  historical_observations: FreightMarketObservation[];
  dataset_versions: DatasetVersionReference[];
  feature_set_version: string;
  external_features: ExternalExplanatoryFeature[];
  allow_synthetic_data: boolean;
  allow_mixed_real_and_synthetic: boolean;
}

export interface TrainingWindowMetadata {
  start: string;
  end: string;
  training_cutoff: string;
}

export interface CalibrationMetadata {
  evaluation_id: string;
  assessed_at: string;
  out_of_sample_observations: number;
  pinball_loss: number | null;
  interval_coverage: number | null;
  notes: string | null;
}

export interface FreightForecastDistribution {
  forecast_contract_version: "1.0";
  forecast_id: string;
  generated_at: string;
  as_of: string;
  target_timestamp: string;
  target_measure: FreightMeasureType;
  unit: FreightUnit;
  currency: Currency | null;
  route_id: string;
  vessel_class: VesselSizeClass;
  p10: number;
  p25: number;
  p50: number;
  p75: number;
  p90: number;
  model_id: string;
  model_version: string;
  feature_set_version: string;
  dataset_versions: DatasetVersionReference[];
  training_window: TrainingWindowMetadata;
  calibration: CalibrationMetadata | null;
}

export interface FreightForecastBatch {
  requested_target_timestamps: string[];
  distributions: FreightForecastDistribution[];
}

export interface TimeSeriesWindow {
  start: string;
  end: string;
}

export interface TimeSeriesSplitContract {
  evaluation_mode: EvaluationMode;
  train: TimeSeriesWindow;
  validation: TimeSeriesWindow;
  test: TimeSeriesWindow;
  random_split: false;
  walk_forward_step_days: number | null;
  feature_availability_policy: "AS_OF_PREDICTION_TIME";
}

export interface DatasetReadinessConfiguration {
  minimum_temporal_coverage_days: number;
  maximum_gap_days: number | null;
  require_single_measure_type: boolean;
  allow_mixed_real_and_synthetic: boolean;
}

export interface ObservationCoverageReport {
  observation_count: number;
  period_start: string | null;
  period_end: string | null;
  temporal_coverage_days: number | null;
  maximum_observed_gap_days: number | null;
}

export interface DatasetReadinessReport {
  dataset_id: string;
  dataset_version: string;
  status: DatasetReadinessStatus;
  observation_coverage: ObservationCoverageReport;
  route_coverage: string[];
  vessel_class_coverage: VesselSizeClass[];
  measure_types: FreightMeasureType[];
  missingness_counts: Record<string, number>;
  provenance_quality: ProvenanceQuality;
  licence_status: LicenceStatus;
  synthetic_observation_percentage: number;
  critical_errors: string[];
  warnings: string[];
  configuration: DatasetReadinessConfiguration;
}

export interface DatasetRegistryEntry {
  manifest: FreightDatasetManifest;
  readiness: DatasetReadinessReport;
}

export interface FreightDatasetRegistry {
  schema_version: "1.0";
  entries: DatasetRegistryEntry[];
}

// Phase D1 deterministic voyage-economics API contracts. Decimal values are
// serialized as strings in responses so monetary and physical precision survives JSON.

export type DecimalInput = string | number;
export type DecimalOutput = string;
export type DistanceBasis =
  | "MARITIME_ROUTE"
  | "MARITIME_ROUTE_APPROXIMATION"
  | "GEODESIC_APPROXIMATION";
export type RouteResolutionStatus = "RESOLVED" | "UNRESOLVED";
export type RouteFailureCode =
  | "MISSING_ENDPOINT_COORDINATE"
  | "SAME_ENDPOINT"
  | "ENDPOINT_CANNOT_BE_SNAPPED"
  | "ROUTE_UNAVAILABLE"
  | "PROVIDER_FAILURE"
  | "UNSUPPORTED_RESTRICTION"
  | "CORRUPTED_NETWORK"
  | "MISSING_PROVIDER_DEPENDENCY"
  | "PROVIDER_VERSION_MISMATCH"
  | "SANITY_CHECK_FAILED";
export type CoordinateQuality =
  | "AUTHORITATIVE_PORT_REFERENCE"
  | "AUTHORITATIVE_TERMINAL_REFERENCE"
  | "AUTHORITATIVE_PILOT_BOARDING_REFERENCE"
  | "AUTHORITATIVE_PORT_LEVEL_MARITIME_REFERENCE"
  | "OTHER_APPROXIMATION";
export type RouteValidationStatus =
  | "WITHIN_TOLERANCE"
  | "OUTSIDE_TOLERANCE"
  | "UNRESOLVED";

export interface RouteCoordinate {
  latitude: number;
  longitude: number;
}

export interface RouteEndpointReference {
  location_id: string;
  name: string;
  port_id: string | null;
  terminal_id: string | null;
  coordinate_quality: CoordinateQuality;
  reference_point: GeographicReferencePoint | null;
  notes: string | null;
}

export interface MaritimeRoutingOptions {
  algorithm?: "dijkstra";
  snap_warning_threshold_nm?: DecimalInput;
  route_ratio_review_threshold?: DecimalInput;
  excluded_passages?: string[];
}

export interface RouteDistanceRequest {
  route_id: string;
  origin_location_id: string;
  destination_location_id: string;
  options?: MaritimeRoutingOptions;
}

export interface EndpointSnap {
  requested_coordinate: RouteCoordinate;
  snapped_coordinate: RouteCoordinate;
  snap_distance_nm: DecimalOutput;
  warning_threshold_nm: DecimalOutput;
  exceeds_warning_threshold: boolean;
}

export interface RouteEndpointResult {
  reference: RouteEndpointReference;
  snap: EndpointSnap | null;
}

export interface GeoJsonLineString {
  type: "LineString";
  coordinates: [number, number][];
}

export interface DistanceConversion {
  provider_value: DecimalOutput;
  provider_unit: "km";
  nautical_miles: DecimalOutput;
  method: "kilometres / 1.852";
  standard: "SI nautical mile = exactly 1852 metres";
}

export interface RouteSanityChecks {
  geodesic_lower_bound_nm: DecimalOutput;
  maritime_to_geodesic_ratio: DecimalOutput;
  geodesic_lower_bound_passed: true;
  geometry_valid: true;
  antimeridian_crossing: boolean;
}

export interface RouteCalculationFingerprint {
  provider_id: string;
  provider_version: string;
  network_version: string;
  origin: RouteCoordinate;
  destination: RouteCoordinate;
  routing_options: Required<MaritimeRoutingOptions>;
  result_hash: string;
  fingerprint: string;
}

export interface RouteArtifactLineage {
  artifact_version: string;
  supersedes_artifact: string;
  supersedes_fingerprint: string;
  change_reason: string;
}

export interface MaritimeRouteResult {
  schema_version: "1.0";
  route_id: string;
  label: "Open-source maritime-route approximation";
  status: RouteResolutionStatus;
  failure_code: RouteFailureCode | null;
  provider_id: string;
  provider_version: string;
  network_id: string;
  network_version: string;
  network_sha256: string;
  origin: RouteEndpointResult;
  destination: RouteEndpointResult;
  geometry: GeoJsonLineString | null;
  distance: DistanceConversion | null;
  calculated_at: string;
  route_classification: "MARITIME_ROUTE_APPROXIMATION";
  fingerprint: RouteCalculationFingerprint | null;
  lineage: RouteArtifactLineage | null;
  sanity_checks: RouteSanityChecks | null;
  provenance: Provenance;
  warnings: string[];
  navigational_disclaimer: string;
}

export interface RouteDistanceValidation {
  primary_distance_nm: DecimalOutput;
  reference_distance_nm: DecimalOutput | null;
  absolute_difference_nm: DecimalOutput | null;
  percentage_difference: DecimalOutput | null;
  reference_source: Provenance | null;
  status: RouteValidationStatus;
}
export type FuelType = "VLSFO" | "MGO_MDO" | "OTHER";
export type FuelOperatingMode =
  | "BALLAST_SAILING"
  | "LADEN_SAILING"
  | "PORT_IDLE"
  | "PORT_WORKING";
export type FuelActivity =
  | "BALLAST_SEA"
  | "LADEN_SEA"
  | "LOADING"
  | "DISCHARGING"
  | "LOADING_WAIT"
  | "DISCHARGE_WAIT"
  | "OTHER_PORT_WAIT";
export type VoyageCharterStructure =
  | "VOYAGE_CHARTER"
  | "TIME_CHARTER"
  | "CONTRACT_OF_AFFREIGHTMENT"
  | "UNKNOWN";
export type HireDaysMethod =
  | "EXPLICIT_CONTRACT_PERIOD"
  | "DERIVED_TOTAL_VOYAGE"
  | "DERIVED_EXCLUDING_BALLAST";
export type CostSectionType =
  | "ORIGIN_PORT"
  | "DESTINATION_PORT"
  | "TRANSIT"
  | "COMMERCIAL_ADJUSTMENTS"
  | "OTHER";
export type CostCoverageStatus = "COMPLETE" | "PARTIAL" | "UNKNOWN";
export type CostDirection = "CHARGE" | "CREDIT";
export type EconomicsCompletenessStatus = "COMPLETE" | "PARTIAL" | "UNRESOLVED";
export type AssumptionClass =
  | "AUTHORITATIVE"
  | "OBSERVED"
  | "USER_SUPPLIED"
  | "MODEL_ESTIMATED"
  | "SCENARIO"
  | "SCENARIO_ASSUMPTION"
  | "SYNTHETIC"
  | "UNKNOWN";
export type DeliveredTonnageBasis = "PARCEL_TONNAGE" | "EXPLICIT_DELIVERED_TONNAGE";
export type TimelineComponent =
  | "BALLAST_SEA"
  | "LADEN_SEA"
  | "LOADING"
  | "DISCHARGE"
  | "LOADING_WAIT"
  | "DISCHARGE_WAIT"
  | "OTHER_PORT_WAIT"
  | "TOTAL_VOYAGE";
export type CostCategory =
  | "HIRE"
  | "BALLAST_BUNKER"
  | "LADEN_BUNKER"
  | "PORT_WORKING_BUNKER"
  | "WAITING_BUNKER"
  | "PORT_DUES"
  | "BERTH_CHARGES"
  | "PILOTAGE"
  | "TOWAGE"
  | "AGENCY"
  | "STEVEDORING"
  | "OTHER_PORT_COST"
  | "CANAL_TRANSIT"
  | "DEMURRAGE"
  | "DESPATCH"
  | "OTHER_EXPLICIT_COST";

export interface VoyageLocation {
  location_id: string;
  name: string;
  port_id: string | null;
  terminal_id: string | null;
  berth_id: string | null;
}

export interface EconomicsAssumption {
  assumption_id: string;
  label: string;
  classification: AssumptionClass;
  value_description: string;
  provenance: Provenance;
  notes: string | null;
}

export interface SeaDistanceInput {
  nautical_miles: DecimalInput;
  basis: DistanceBasis;
  input_reference: string;
  provenance: Provenance;
}

export interface VesselSpeedInput {
  knots: DecimalInput;
  input_reference: string;
  provenance: Provenance;
}

export interface SeaLegInput {
  distance: SeaDistanceInput;
  speed: VesselSpeedInput;
}

export interface HandlingRateInput {
  metric_tonnes_per_hour: DecimalInput;
  input_reference: string;
  provenance: Provenance;
}

export interface ExplicitDurationInput {
  hours: DecimalInput;
  input_reference: string;
  provenance: Provenance;
}

export interface FuelConsumptionRateInput {
  operating_mode: FuelOperatingMode;
  fuel_type: FuelType;
  other_fuel_name: string | null;
  metric_tonnes_per_day: DecimalInput;
  input_reference: string;
  provenance: Provenance;
}

export interface FuelConsumptionProfileInput {
  rates: FuelConsumptionRateInput[];
  is_complete_for_vessel: boolean;
}

export interface BunkerPriceInput {
  fuel_type: FuelType;
  other_fuel_name: string | null;
  amount_per_metric_tonne: DecimalInput;
  currency: Currency;
  unit: "CURRENCY_PER_METRIC_TONNE";
  as_of: string;
  input_reference: string;
  provenance: Provenance;
}

export interface TimeCharterHireInput {
  amount_per_day: DecimalInput;
  currency: Currency;
  unit: "CURRENCY_PER_DAY";
  days_method: HireDaysMethod;
  explicit_applicable_days: DecimalInput | null;
  ballast_positioning_included: boolean;
  input_reference: string;
  provenance: Provenance;
}

export interface CoaVoyageContextInput {
  agreement_reference: string;
  voyage_reference: string;
  input_reference: string;
  provenance: Provenance;
  notes: string | null;
}

export interface ExplicitCostInput {
  cost_id: string;
  category: CostCategory;
  description: string;
  amount: DecimalInput;
  currency: Currency;
  direction: CostDirection;
  calculation_method: string;
  input_references: string[];
  provenance: Provenance;
}

export interface CostSectionInput {
  section_type: CostSectionType;
  coverage_status: CostCoverageStatus;
  lines: ExplicitCostInput[];
  explicit_zero_confirmed: boolean;
  input_reference: string;
  provenance: Provenance;
}

export interface FeasibilityAssessmentReference {
  assessment_id: string;
  location_id: string;
  status: FeasibilityStatus;
  notes: string[];
  provenance: Provenance;
}

export interface VoyageEconomicsRequest {
  schema_version: "1.0";
  voyage_id: string;
  voyage_reference: string;
  calculation_as_of: string;
  vessel: Vessel;
  commodity: CommodityType;
  parcel_tonnage_mt: DecimalInput;
  delivered_tonnage_basis: DeliveredTonnageBasis;
  explicit_delivered_tonnage_mt: DecimalInput | null;
  origin: VoyageLocation;
  destination: VoyageLocation;
  ballast_origin: VoyageLocation | null;
  route: FreightRoute;
  laden_leg: SeaLegInput;
  ballast_leg: SeaLegInput | null;
  loading_rate: HandlingRateInput | null;
  discharge_rate: HandlingRateInput | null;
  loading_wait: ExplicitDurationInput | null;
  discharge_wait: ExplicitDurationInput | null;
  other_port_wait: ExplicitDurationInput | null;
  charter_structure: VoyageCharterStructure;
  currency: Currency;
  fuel_consumption: FuelConsumptionProfileInput | null;
  bunker_prices: BunkerPriceInput[];
  time_charter_hire: TimeCharterHireInput | null;
  coa_context: CoaVoyageContextInput | null;
  cost_sections: CostSectionInput[];
  feasibility_assessments: FeasibilityAssessmentReference[];
  assumptions: EconomicsAssumption[];
  quoted_market_freight: FreightMarketObservation | null;
  provenance: Provenance;
}

export interface TimelineCalculationLine {
  component: TimelineComponent;
  duration_days: DecimalOutput;
  calculation_method: string;
  input_references: string[];
}

export interface VoyageTimeline {
  ballast_sea_days: DecimalOutput | null;
  laden_sea_days: DecimalOutput;
  loading_days: DecimalOutput | null;
  discharge_days: DecimalOutput | null;
  loading_wait_days: DecimalOutput | null;
  discharge_wait_days: DecimalOutput | null;
  other_port_wait_days: DecimalOutput | null;
  total_voyage_days: DecimalOutput | null;
  calculation_lineage: TimelineCalculationLine[];
}

export interface FuelCostLine {
  activity: FuelActivity;
  operating_mode: FuelOperatingMode;
  fuel_type: FuelType;
  other_fuel_name: string | null;
  duration_days: DecimalOutput;
  consumption_rate_mt_per_day: DecimalOutput;
  quantity_metric_tonnes: DecimalOutput;
  bunker_price_per_metric_tonne: DecimalOutput;
  cost_amount: DecimalOutput;
  currency: Currency;
  input_references: string[];
}

export interface VoyageCostLine {
  cost_line_id: string;
  category: CostCategory;
  description: string;
  amount: DecimalOutput;
  currency: Currency;
  direction: CostDirection;
  calculation_method: string;
  input_references: string[];
  provenance: Provenance[];
}

export interface VoyageEconomicsResult {
  schema_version: "1.0";
  engine_version: "voyage-economics-1.0.0";
  voyage_id: string;
  voyage_reference: string;
  calculated_at: string;
  cost_semantic: "IMPLIED_VOYAGE_ECONOMIC_COST";
  market_freight_rate: null;
  feasibility_status: FeasibilityStatus;
  feasibility_warnings: string[];
  executable: boolean;
  timeline: VoyageTimeline;
  fuel_breakdown: FuelCostLine[];
  cost_lines: VoyageCostLine[];
  known_cost_subtotal: DecimalOutput;
  total_voyage_cost: DecimalOutput | null;
  implied_voyage_economic_cost_per_delivered_tonne: DecimalOutput | null;
  delivered_tonnage_mt: DecimalOutput;
  delivered_tonnage_basis: DeliveredTonnageBasis;
  completeness_status: EconomicsCompletenessStatus;
  missing_inputs: string[];
  assumptions: EconomicsAssumption[];
  quoted_market_freight: FreightMarketObservation | null;
  provenance: Provenance;
}

export type ScenarioInputClass =
  | "AUTHORITATIVE_OBSERVED"
  | "SCENARIO_ASSUMPTION"
  | "UNKNOWN";

export interface ScenarioInputRecord {
  input_id: string;
  label: string;
  classification: ScenarioInputClass;
  value_description: string | null;
  provenance: Provenance;
  notes: string | null;
}

export interface FeasibilityGate {
  aggregate_status: FeasibilityStatus;
  permits_analytical_economics: boolean;
  operationally_cleared: false;
  evaluation_order: "ORIGIN_AND_DESTINATION_FEASIBILITY_BEFORE_VOYAGE_ECONOMICS";
  notes: string[];
}

export interface SyntheticContentSummary {
  denominator: "classified_input_records";
  classified_record_count: number;
  synthetic_record_count: number;
  synthetic_record_percentage: DecimalOutput;
  contains_synthetic_data: true;
  decision_safe: false;
}

export type ReferenceScenarioStatus =
  | "CALCULATED_WITH_FEASIBILITY_CAVEATS"
  | "BLOCKED_BY_FEASIBILITY";

export interface TfRc01ReferenceCaseResult {
  schema_version: "1.0";
  scenario_id: "TF-RC01-BASE";
  scenario_version: "1.0";
  title: "TF-RC01 — Prototype Reference Voyage";
  banner: "Prototype scenario result — not an observed SAIL voyage, market freight rate, charter quote, or Baltic assessment.";
  status: ReferenceScenarioStatus;
  analytical_economics_completed: boolean;
  operationally_executable: false;
  route_artifact: string;
  route: MaritimeRouteResult;
  vessel: Vessel;
  origin_feasibility: DbctVesselCompatibilityResult;
  destination_feasibility: VesselBerthFeasibilityResult;
  feasibility_gate: FeasibilityGate;
  economics_result: VoyageEconomicsResult | null;
  classified_inputs: ScenarioInputRecord[];
  synthetic_content: SyntheticContentSummary;
  generated_at: string;
  engine_version: "tf-rc01-reference-case-1.0.0";
  provenance: Provenance;
}
export * from "./external-planning-v2";
