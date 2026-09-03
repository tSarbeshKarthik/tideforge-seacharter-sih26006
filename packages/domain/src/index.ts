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
