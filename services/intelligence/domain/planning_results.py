"""Versioned quantitative outputs, with nulls for uncomputed quantities."""

from datetime import date
from typing import Literal

from domain.cost_scope import CostComponent
from domain.entities import Vessel
from domain.enums import FeasibilityStatus
from domain.external_planning import ExecutionMode, PlanningModel, PlanningVesselClass
from domain.planning_inputs import (
    JointScenarioConfig,
    PlanningEvidence,
    PlanningPolicy,
    RouteChoice,
)
from domain.route_rate_forecasting import RouteRateForecastResult


class ConstraintResult(PlanningModel):
    name: str
    status: FeasibilityStatus
    reason: str
    evidence_reference: str | None = None


class PlanningFeasibilityResult(PlanningModel):
    status: FeasibilityStatus
    constraints: tuple[ConstraintResult, ...]
    conditions: tuple[str, ...]
    booking_clearance: Literal[False] = False


class PositioningResult(PlanningModel):
    status: Literal["KNOWN", "POSITIONING_UNKNOWN", "UNAVAILABLE"]
    starting_location: str | None = None
    position_observed_at: str | None = None
    distance_nm: float | None = None
    ballast_days: float | None = None
    ballast_fuel_mt: float | None = None
    ballast_cost_usd: float | None = None
    available_at_loading: date | None = None
    idle_days: float | None = None
    idle_cost_usd: float | None = None
    alternative_employment: Literal["INPUT_REQUIRED"] = "INPUT_REQUIRED"
    reasons: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()


class ParcelAnalysis(PlanningModel):
    usable_capacity_mt: float | None
    cargo_carried_mt: float | None
    unused_capacity_mt: float | None
    residual_requirement_mt: float | None
    number_of_voyages: int | None
    parcel_efficiency: float | None
    can_fulfill: bool | None


class VesselCandidate(PlanningModel):
    candidate_id: str
    vessel_id: str | None
    vessel_class: PlanningVesselClass
    route: RouteChoice
    vessel_particulars: Vessel | None = None
    profile_kind: Literal["ACTUAL", "PLANNING_PROFILE", "INPUT_REQUIRED"]
    feasibility: PlanningFeasibilityResult
    parcel: ParcelAnalysis
    route_distance_nm: float | None
    route_evidence: str | None
    route_label: str | None
    positioning: PositioningResult
    turnaround_days: float | None
    waiting_days: float | None
    forecasts: tuple[RouteRateForecastResult, ...] = ()
    forecast_status: str = "NOT_ASSESSED"
    economics_status: Literal["NOT_ASSESSED", "COMPLETE", "INCOMPLETE"] = "NOT_ASSESSED"
    risk_ready: bool = False
    blocked_reasons: tuple[str, ...]
    evidence: tuple[PlanningEvidence, ...]


class VoyagePlan(PlanningModel):
    voyage_id: str
    candidate_id: str
    vessel_id: str
    vessel_class: PlanningVesselClass
    route: RouteChoice
    cargo_mt: float
    loading_date: date
    arrival_date: date
    cycle_end: date
    contract_offer_id: str | None = None
    contract_quantity_mt: float = 0
    price_fixed_fraction: float = 0
    capacity_coverage_fraction: float = 0
    spot_review_date: date
    waiting_days: float
    idle_days: float


class EconomicsResult(PlanningModel):
    completeness: Literal["COMPLETE", "INCOMPLETE"]
    total_usd: float | None
    included: tuple[CostComponent, ...]
    excluded: tuple[CostComponent, ...]
    embedded_in_freight: tuple[CostComponent, ...]
    assumed: tuple[CostComponent, ...]
    unresolved: tuple[str, ...]
    component_costs_usd: dict[str, float]


class RiskMetrics(PlanningModel):
    expected_economic_cost_usd: float
    expected_cost_per_delivered_tonne: float | None
    economic_cost_cvar95_usd: float
    expected_monetized_loss_usd: float | None
    monetized_loss_cvar95_usd: float | None
    expected_shortfall_mt: float
    shortfall_probability: float
    late_delivery_probability: float
    expected_waiting_days: float
    expected_idle_days: float
    expected_delay_days: float
    storage_violation_probability: float
    expected_delivered_mt: float
    objective_usd: float
    objective_components_usd: dict[str, float]
    frequency_interpretation: Literal["ASSUMPTION_OR_STRESS", "CALIBRATED_SCENARIOS"]


PlanningAction = Literal["FIX_NOW", "WAIT_TO_REVIEW_DATE", "PARTIAL_FIX", "CONTRACT_COVERAGE"]
ContractKind = Literal["REPEATED_SPOT", "SHORT_TERM_COA", "MEDIUM_TERM_COA", "PARTIAL_COVERAGE"]
SolverStatus = Literal[
    "OPTIMAL_ON_DECLARED_GRID", "INFEASIBLE", "INPUT_REQUIRED", "LIMIT_REACHED", "TIMEOUT", "FAILED"
]


class PlanAlternative(PlanningModel):
    alternative_id: str
    action: Literal["FIX_NOW", "WAIT_TO_REVIEW_DATE", "PARTIAL_FIX", "CONTRACT_COVERAGE"]
    contract_structure: Literal[
        "REPEATED_SPOT", "SHORT_TERM_COA", "MEDIUM_TERM_COA", "PARTIAL_COVERAGE"
    ]
    voyages: tuple[VoyagePlan, ...]
    price_fixation_fraction: float
    capacity_coverage_fraction: float
    residual_spot_exposure_fraction: float
    risk: RiskMetrics
    economics: tuple[EconomicsResult, ...]
    unresolved_reasons: tuple[str, ...]
    forecasts: tuple[RouteRateForecastResult, ...]
    half_sample_objective_usd: float
    half_sample_expected_cost_usd: float
    half_sample_cvar95_usd: float


class RejectedAlternative(PlanningModel):
    alternative_id: str
    reasons: tuple[str, ...]


class ScenarioSummary(PlanningModel):
    configuration: JointScenarioConfig | None = None
    version: Literal["external-joint-2.0"] = "external-joint-2.0"
    status: Literal["READY", "UNAVAILABLE"]
    seed: int | None
    scenario_count: int
    fingerprint: str | None
    calibration_status: Literal["ASSUMPTION_OR_STRESS", "CALIBRATED_SCENARIOS", "UNAVAILABLE"]
    dependence_method: Literal["SHARED_UNIFORM_WITHIN_GROUP_INDEPENDENT_BETWEEN_GROUPS"] = (
        "SHARED_UNIFORM_WITHIN_GROUP_INDEPENDENT_BETWEEN_GROUPS"
    )
    assumptions: tuple[str, ...]
    expected_cost_relative_change: float | None = None
    cvar_relative_change: float | None = None
    half_sample_winner: str | None = None
    ranking_stable: bool | None = None


class SolverReport(PlanningModel):
    method: Literal["BOUNDED_EXHAUSTIVE_ENUMERATION_V2"] = "BOUNDED_EXHAUSTIVE_ENUMERATION_V2"
    status: Literal[
        "OPTIMAL_ON_DECLARED_GRID",
        "INFEASIBLE",
        "INPUT_REQUIRED",
        "LIMIT_REACHED",
        "TIMEOUT",
        "FAILED",
    ]
    states_visited: int
    alternatives_evaluated: int
    optimality_gap: float | None
    scope: str = "Supplied loading dates, quantity grid, vessel/route choices and contract offers."


class BreakEvenResult(PlanningModel):
    alternative_id: str
    objective_gap_usd: float
    uniform_economic_cost_reduction_usd: float
    winner_fixed_coa_premium_to_tie_usd_per_mt: float | None = None
    reduction_per_tonne_usd: float
    interpretation: str = (
        "Uniform additive cost reduction in every scenario to tie current winner; "
        "holds quantities, schedule, probabilities, penalties and feasibility fixed."
    )


class ProcurementPlanResult(PlanningModel):
    schema_version: Literal["2.0"] = "2.0"
    methodology: Literal["external-planning-2.0"] = "external-planning-2.0"
    plan_id: str
    request_id: str
    as_of: str
    mode: ExecutionMode
    status: Literal["READY_FOR_HUMAN_REVIEW", "PLANNING_ONLY", "BLOCKED"]
    recommendation: PlanAlternative | None
    candidates: tuple[VesselCandidate, ...]
    alternatives: tuple[PlanAlternative, ...]
    rejected_alternatives: tuple[RejectedAlternative, ...]
    scenarios: ScenarioSummary
    solver: SolverReport
    blocked_reasons: tuple[str, ...]
    assumptions: tuple[str, ...]
    explanation: tuple[str, ...]
    break_even: tuple[BreakEvenResult, ...]
    evidence_references: tuple[str, ...]
    policy: PlanningPolicy
    input_fingerprint: str
    execution_ready: bool
    booking_clearance: Literal[False] = False


class ContractComparison(PlanningModel):
    plan: ProcurementPlanResult
    price_fixation_is_capacity_coverage: Literal[False] = False


class VesselCandidateResult(PlanningModel):
    schema_version: Literal["2.0"] = "2.0"
    candidates: tuple[VesselCandidate, ...]
    blocked_reasons: tuple[str, ...]
