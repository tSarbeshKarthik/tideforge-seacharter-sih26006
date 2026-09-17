import type {
  ProcurementPlanRequest,
  ProcurementPlanResult,
  PlannerPlanningVesselClass,
  PlannerRouteRateForecastResult,
} from "@tideforge/domain";
export type { ProcurementPlanRequest, ProcurementPlanResult };
export type Mode =
  "OPERATOR PLANNING" | "REFERENCE DEMO" | "RESEARCH / EVIDENCE";
export type Location = {
  location_id: string;
  name: string;
  roles: string[];
  kind: string;
  evidence_status: string;
  readiness_status: string;
  notes: string;
};
export type Sources = {
  locations: Location[];
  sources: { group: string; status: string; note: string }[];
};
export type Readiness = {
  readiness: Record<string, unknown>;
  forecasts: PlannerRouteRateForecastResult[];
  errors: string[];
};
export type Receipt = {
  ledger_id: string;
  plan_id: string;
  created_at: string;
  mode: string;
  request_fingerprint: string;
  output_fingerprint: string;
  receipt_fingerprint: string;
  durable: boolean;
  [key: string]: unknown;
};
export type Draft = {
  commodity: string;
  quantity: string;
  origin: string;
  destination: string;
  asOf: string;
  shipmentStart: string;
  shipmentEnd: string;
  horizonStart: string;
  horizonEnd: string;
  reviewDates: string;
  loadingDates: string;
  risk: string;
  classes: PlannerPlanningVesselClass[];
  quantityStep: string;
  maxVoyages: string;
  minParcel: string;
  maxParcel: string;
  perspective: string;
  tailWeight: string;
  advanced: string;
  treatments: Record<string, string>;
};
export const CLASSES: PlannerPlanningVesselClass[] = [
  "HANDYSIZE",
  "SUPRAMAX",
  "PANAMAX",
  "CAPESIZE",
];
export const COMPONENTS = [
  "QUOTED_FREIGHT",
  "BUNKER",
  "HIRE",
  "PORT",
  "BALLAST",
  "WAITING",
  "CARGO_HANDLING",
  "INSURANCE",
  "PENALTIES",
];
export function initialDraft(): Draft {
  return {
    commodity: "COKING_COAL",
    quantity: "",
    origin: "COUNTRY-AU",
    destination: "PORT-PARADIP",
    asOf: new Date().toISOString().slice(0, 10),
    shipmentStart: "",
    shipmentEnd: "",
    horizonStart: "",
    horizonEnd: "",
    reviewDates: "",
    loadingDates: "",
    risk: "BALANCED",
    classes: [...CLASSES],
    quantityStep: "",
    maxVoyages: "6",
    minParcel: "",
    maxParcel: "",
    perspective: "CHARTERER",
    tailWeight: "0.5",
    advanced: "{}",
    treatments: Object.fromEntries(COMPONENTS.map((c) => [c, "UNKNOWN"])),
  };
}
export function buildRequest(d: Draft): ProcurementPlanRequest {
  const positive = (s: string, name: string) => {
    const n = Number(s);
    if (!Number.isFinite(n) || n <= 0)
      throw new Error(`${name} must be positive.`);
    return n;
  };
  const quantity = positive(d.quantity, "Cargo quantity");
  const dates = [
    d.asOf,
    d.horizonStart,
    d.shipmentStart,
    d.shipmentEnd,
    d.horizonEnd,
  ];
  if (
    dates.some((x) => !/^\d{4}-\d{2}-\d{2}$/.test(x)) ||
    dates.some((x, i) => i > 0 && x < dates[i - 1])
  )
    throw new Error(
      "Set ordered dates: as-of ≤ contract start ≤ shipment start ≤ shipment end ≤ contract end.",
    );
  if (!d.classes.length) throw new Error("Select at least one vessel class.");
  const advanced = JSON.parse(d.advanced);
  const allowed = [
    "vessels",
    "alternative_routes",
    "offers",
    "costs",
    "cargo_schedule",
    "scenarios",
    "policy",
    "operator_evidence",
    "inventory_requirements",
    "delivery_requirements",
    "number_of_voyages",
    "commercial_basis",
    "spot_fixation_fractions",
  ];
  if (
    !advanced ||
    Array.isArray(advanced) ||
    typeof advanced !== "object" ||
    Object.keys(advanced).some((k) => !allowed.includes(k))
  )
    throw new Error(
      "Advanced inputs contain an unsupported field. See the typed planning schema.",
    );
  const asOf = `${d.asOf}T00:00:00Z`;
  const evidence = {
    reference: "operator://declared-risk-preference",
    available_at: asOf,
    valid_until: `${d.horizonEnd}T23:59:59Z`,
    quality: "UNKNOWN",
    operational_use: false,
    assumption: true,
  };
  const splitDates = (s: string) =>
    s
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean);
  const tail = Number(d.tailWeight);
  if (!Number.isFinite(tail) || tail < 0)
    throw new Error("Economic tail weight must be nonnegative.");
  return {
    schema_version: "2.0",
    procurement: {
      schema_version: "1.0",
      request_id: `operator-${crypto.randomUUID()}`,
      mode: "OPERATIONAL_DECISION_SUPPORT",
      as_of: asOf,
      commodity: d.commodity,
      total_cargo_quantity_mt: quantity,
      quantity_basis: "WET_METRIC_TONNE",
      origin_location_id: d.origin,
      destination_location_id: d.destination,
      route_definition_version: "operator-route-v1",
      shipment_window_start: d.shipmentStart,
      shipment_window_end: d.shipmentEnd,
      contract_horizon_start: d.horizonStart,
      contract_horizon_end: d.horizonEnd,
      permitted_vessel_classes: d.classes,
      preferred_vessel_classes: [],
      risk_preference: d.risk,
      minimum_parcel_mt: d.minParcel
        ? positive(d.minParcel, "Minimum parcel")
        : null,
      maximum_parcel_mt: d.maxParcel
        ? positive(d.maxParcel, "Maximum parcel")
        : null,
      commercial_basis: advanced.commercial_basis ?? {
        contract_type: "SPOT",
        rate_basis_id: "VOYAGE_FREIGHT_USD_PER_MT_V1",
        rate_status: "INDICATIVE_QUOTE",
        gross_or_net: "UNKNOWN",
        commission_status: "UNKNOWN",
        cost_scope: {
          cost_scope_id: "operator-scope-v1",
          perspective: d.perspective,
          allocations: COMPONENTS.map((component) => ({
            component,
            treatment: d.treatments[component],
            evidence_reference: null,
          })),
        },
      },
      operator_evidence: advanced.operator_evidence ?? [],
      inventory_requirements: advanced.inventory_requirements ?? null,
      delivery_requirements: advanced.delivery_requirements ?? null,
      number_of_voyages: advanced.number_of_voyages ?? null,
    },
    quantity_step_mt: positive(d.quantityStep, "Quantity grid step"),
    maximum_voyages: positive(d.maxVoyages, "Maximum voyages"),
    loading_dates: splitDates(d.loadingDates),
    review_dates: splitDates(d.reviewDates),
    vessels: advanced.vessels ?? [],
    alternative_routes: advanced.alternative_routes ?? [],
    offers: advanced.offers ?? [],
    costs: advanced.costs ?? [],
    cargo_schedule: advanced.cargo_schedule ?? null,
    scenarios: advanced.scenarios ?? null,
    spot_fixation_fractions: advanced.spot_fixation_fractions ?? [0, 0.5, 1],
    policy: advanced.policy ?? {
      economic_tail_weight: tail,
      monetized_tail_weight: 0,
      evidence,
      maximum_states: 10000,
      maximum_evaluations: 10000,
      timeout_seconds: 30,
    },
  } as ProcurementPlanRequest;
}
