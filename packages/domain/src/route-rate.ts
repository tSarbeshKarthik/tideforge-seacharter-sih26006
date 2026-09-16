/** External planning v1. Dates are ISO 8601; timestamps require an explicit offset. */
import type { CommodityType, ContractStructure, ProvenanceQuality } from "./index";

export type ExecutionMode = "REFERENCE_DEMO" | "RESEARCH_ANALYSIS" | "OPERATIONAL_DECISION_SUPPORT";
export type PlanningVesselClass = "HANDYSIZE" | "SUPRAMAX" | "PANAMAX" | "CAPESIZE";
export type ReadinessStatus = "READY" | "PARTIAL" | "BLOCKED" | "UNKNOWN" | "DATA_REQUIRED" |
  "MODEL_REQUIRED" | "OPERATOR_INPUT_REQUIRED";
export type PlanningReason =
  | "INVALID_RECORD" | "MISSING_TARGET" | "INVALID_RATE" | "INVALID_QUANTITY" | "INVALID_DATE"
  | "REVERSED_LAYCAN" | "UNAVAILABLE_AT_AS_OF" | "AMBIGUOUS_COMMERCIAL_TERMS"
  | "UNSUPPORTED_RATE_BASIS" | "UNSUPPORTED_UNIT" | "NON_FIXTURE_TARGET" | "RIGHTS_UNAVAILABLE"
  | "RIGHTS_EXPIRED" | "TRAINING_USE_PROHIBITED" | "OPERATIONAL_USE_PROHIBITED" | "SYNTHETIC_TARGET"
  | "DUPLICATE_FIXTURE" | "CONFLICTING_REVISION" | "SUPERSEDED_REVISION" | "ROUTE_IDENTITY_UNRESOLVED"
  | "UNSUPPORTED_ROUTE" | "UNSUPPORTED_VESSEL_CLASS" | "UNSUPPORTED_COMMODITY"
  | "INCOMPATIBLE_COMMERCIAL_BASIS" | "PROVENANCE_UNRESOLVED" | "SOURCE_LINEAGE_MISMATCH"
  | "NO_ELIGIBLE_FIXTURES" | "QUANTITY_OUTSIDE_OBSERVED_SUPPORT" | "MODEL_NOT_INSTALLED"
  | "EVIDENCE_REQUIRED" | "CLEARANCE_NOT_ASSESSED" | "ECONOMIC_INPUTS_REQUIRED"
  | "CONTRACT_INPUTS_REQUIRED" | "OPTIMIZATION_NOT_IMPLEMENTED" | "PLANNING_EVALUATION_REQUIRED" | "EXECUTION_BLOCKED"
  | "OPERATOR_EVIDENCE_REQUIRED" | "PARCEL_QUANTITY_REQUIRED";

export interface ReadinessCheck {
  status: ReadinessStatus;
  reasons: PlanningReason[];
  detail: string;
}
export type CommercialPerspective = "CHARTERER" | "OWNER_OPERATOR" | "WHOLE_SYSTEM_ANALYTICAL";
export type CostComponent = "QUOTED_FREIGHT" | "BUNKER" | "HIRE" | "PORT" | "BALLAST" | "WAITING" |
  "CARGO_HANDLING" | "INSURANCE" | "PENALTIES";
export type CostTreatment = "SEPARATE" | "INCLUDED_IN_FREIGHT" | "EXCLUDED" | "UNKNOWN";
export interface CostAllocation {
  component: CostComponent;
  treatment: CostTreatment;
  evidence_reference: string | null;
}
export interface CommercialCostScope {
  cost_scope_id: string;
  perspective: CommercialPerspective;
  allocations: CostAllocation[];
}
export interface CommercialRateBasis {
  contract_type: ContractStructure;
  rate_basis_id: string;
  rate_status: "CONCLUDED_FIXTURE" | "INDICATIVE_QUOTE";
  gross_or_net: "GROSS" | "NET" | "UNKNOWN";
  commission_status: "INCLUDED" | "EXCLUDED" | "UNKNOWN";
  cost_scope: CommercialCostScope;
}
export type QuantityBasis = "WET_METRIC_TONNE" | "DRY_METRIC_TONNE";
export interface FixtureSource {
  source_id: string;
  source_version: string;
  raw_sha256: string;
  evidence_locator: string;
}
export interface HistoricalFreightFixture extends CommercialRateBasis, FixtureSource {
  schema_version: "1.0";
  fixture_id: string;
  source_record_id: string;
  revision_id: number;
  fixture_date: string;
  label_available_at: string;
  ingested_at: string;
  timestamp_precision: "DATE" | "SECOND";
  origin_location_id: string;
  destination_location_id: string;
  route_definition_version: string;
  vessel_class: PlanningVesselClass;
  commodity: CommodityType;
  cargo_quantity_mt: number;
  quantity_basis: QuantityBasis;
  laycan_start: string;
  laycan_end: string;
  target_measure: "FIXTURE_RATE";
  target_unit: "USD_PER_MT";
  freight_rate_usd_per_mt: number;
  provenance_quality: ProvenanceQuality;
  rights_id: string;
  allowed_uses: ("TRAINING" | "RESEARCH" | "OPERATIONAL_INFERENCE" | "DISPLAY")[];
  rights_valid_from: string;
  rights_valid_to: string;
  redistribution_policy: "PROHIBITED" | "INTERNAL_ONLY" | "PERMITTED_WITH_ATTRIBUTION";
  is_synthetic: boolean;
  quality_flags: string[];
}
export interface ComparabilityResult { comparable: boolean; reasons: PlanningReason[] }
export interface FixtureRejection {
  record_sha256: string;
  raw_record_json: string;
  reasons: PlanningReason[];
  field_errors: string[];
}
export interface IneligibleFixture { fixture: HistoricalFreightFixture; reasons: PlanningReason[] }
export interface FixtureIngestionResult {
  schema_version: "1.0";
  mode: ExecutionMode;
  source: FixtureSource;
  source_checksum: string;
  checksum_basis: "CSV_BYTES" | "CANONICAL_NORMALIZED_ROWS";
  as_of: string;
  accepted_raw_fixtures: HistoricalFreightFixture[];
  rejected_fixtures: FixtureRejection[];
  training_eligible_fixtures: HistoricalFreightFixture[];
  training_ineligible_fixtures: IneligibleFixture[];
  submitted_count: number;
  accepted_count: number;
  rejected_count: number;
  eligible_count: number;
  ineligible_count: number;
}
export interface RouteRateReadinessRequest {
  schema_version: "1.0";
  request_id: string;
  mode: ExecutionMode;
  as_of: string;
  origin_location_id: string;
  destination_location_id: string;
  route_definition_version: string;
  vessel_class: PlanningVesselClass;
  commodity: CommodityType;
  cargo_quantity_mt: number;
  quantity_basis: QuantityBasis;
  commercial_basis: CommercialRateBasis;
  fixing_horizon_start: string;
  fixing_horizon_end: string;
  shipment_window_start: string;
  shipment_window_end: string;
}
export interface RouteRateDataReadiness {
  status: ReadinessStatus;
  eligible_fixture_count: number;
  rejected_fixture_count: number;
  ineligible_fixture_count: number;
  earliest_fixture: string | null;
  latest_fixture: string | null;
  temporal_coverage_days: number | null;
  route_support: boolean;
  vessel_class_support: boolean;
  commodity_support: boolean;
  rate_basis_support: boolean;
  quantity_support: boolean;
  rights_status: ReadinessCheck;
  comparability_status: ReadinessCheck;
  blocked_reasons: PlanningReason[];
  statistical_sufficiency: "NOT_ASSESSED";
  source_checksums: string[];
}
export interface RouteRateModelReadiness {
  status: "NOT_READY" | "EVALUATED" | "READY";
  ready: boolean;
  model_id: string | null;
  forecast: null;
  reason: string;
  training_possible: boolean;
  evaluated_model_exists: boolean;
  approved_model_exists: boolean;
}
export interface RouteRateReadinessResponse {
  schema_version: "1.0";
  request: RouteRateReadinessRequest;
  data_readiness: RouteRateDataReadiness;
  model_readiness: RouteRateModelReadiness;
  operational_readiness: ReadinessCheck;
}
export interface PlanningLocation {
  location_id: string;
  name: string;
  country_iso2: string;
  kind: "COUNTRY" | "PORT" | "TERMINAL" | "UNRESOLVED_AREA";
  roles: ("ORIGIN" | "DESTINATION")[];
  route_endpoint_resolved: boolean;
  evidence_status: "REFERENCE_PRESENT" | "EVIDENCE_REQUIRED";
  readiness_status: ReadinessStatus;
  reference_paths: string[];
  notes: string;
}
export interface PlanningLocationRegistry { schema_version: "1.0"; locations: PlanningLocation[] }
