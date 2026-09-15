/** External operator scope; no TF-RC01 defaults and no execution recommendation. */
import type { CommodityType, ProvenanceQuality, RiskProfile } from "./index";
import type {
  CommercialRateBasis, ExecutionMode, PlanningVesselClass, QuantityBasis,
  ReadinessCheck, RouteRateModelReadiness, RouteRateReadinessResponse,
} from "./route-rate";

export interface OperatorEvidence {
  field_name: string;
  source_reference: string;
  available_at: string;
  provenance_quality: ProvenanceQuality;
  is_assumption: boolean;
}
export interface VoyageCountConstraint { minimum: number; maximum: number }
export interface DeliveryRequirement { delivery_by: string; quantity_mt: number }
export interface InventoryRequirements {
  current_stock_mt: number;
  minimum_stock_mt: number;
  daily_consumption_mt: number;
  measured_at: string;
}
export interface ProcurementRequest {
  schema_version: "1.0";
  request_id: string;
  mode: ExecutionMode;
  as_of: string;
  commodity: CommodityType;
  total_cargo_quantity_mt: number;
  quantity_basis: QuantityBasis;
  origin_location_id: string;
  destination_location_id: string;
  route_definition_version: string;
  shipment_window_start: string;
  shipment_window_end: string;
  contract_horizon_start: string;
  contract_horizon_end: string;
  permitted_vessel_classes: PlanningVesselClass[];
  preferred_vessel_classes: PlanningVesselClass[];
  risk_preference: RiskProfile;
  commercial_basis: CommercialRateBasis;
  number_of_voyages?: VoyageCountConstraint | null;
  minimum_parcel_mt?: number | null;
  maximum_parcel_mt?: number | null;
  inventory_requirements?: InventoryRequirements | null;
  delivery_requirements?: DeliveryRequirement[] | null;
  operator_evidence: OperatorEvidence[];
}
/** API responses serialize every optional request constraint explicitly as null. */
export interface ResolvedProcurementRequest extends ProcurementRequest {
  number_of_voyages: VoyageCountConstraint | null;
  minimum_parcel_mt: number | null;
  maximum_parcel_mt: number | null;
  inventory_requirements: InventoryRequirements | null;
  delivery_requirements: DeliveryRequirement[] | null;
}
export interface ProcurementReadinessResponse {
  schema_version: "1.0";
  request: ResolvedProcurementRequest;
  operator_request_validity: ReadinessCheck;
  route_rate_data: ReadinessCheck;
  route_rate_model: RouteRateModelReadiness;
  route_rate_assessments: RouteRateReadinessResponse[];
  origin_operational_evidence: ReadinessCheck;
  destination_operational_evidence: ReadinessCheck;
  vessel_class_evidence: ReadinessCheck;
  voyage_economic_inputs: ReadinessCheck;
  contract_inputs: ReadinessCheck;
  optimization_readiness: ReadinessCheck;
  execution_readiness: ReadinessCheck;
  recommendation: null;
}
