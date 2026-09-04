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

export type ReferencePointSemantic = "PORT_REFERENCE_POINT" | "TERMINAL_REFERENCE_POINT";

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
