"""Contracts for quantitative charter decision intelligence and scenario replay."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.enums import (
    ContractStructure,
    DecisionRecommendation,
    FeasibilityStatus,
    RiskProfile,
    VesselSizeClass,
)
from domain.internal_ml import ForecastServingMetadata, InternalMarketRegimeSignal
from domain.market import CharterDecision, CharterStrategy, DecisionLedgerEntry


class StrictDecisionModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class DecisionEngineStatus(StrEnum):
    DECIDED = "DECIDED"
    NO_EXECUTABLE_STRATEGY = "NO_EXECUTABLE_STRATEGY"


class ShockType(StrEnum):
    FUEL_SURGE = "FUEL_SURGE"
    PORT_CONGESTION = "PORT_CONGESTION"
    FREIGHT_SURGE = "FREIGHT_SURGE"
    FREIGHT_DROP = "FREIGHT_DROP"
    SUPPLY_TIGHTNESS = "SUPPLY_TIGHTNESS"
    CYCLONE_DISRUPTION = "CYCLONE_DISRUPTION"


class TriangularAssumption(StrictDecisionModel):
    low: float
    mode: float
    high: float
    unit: str = Field(min_length=1)
    classification: Literal["SCENARIO_ASSUMPTION"] = "SCENARIO_ASSUMPTION"

    @model_validator(mode="after")
    def validate_bounds(self) -> TriangularAssumption:
        if not self.low <= self.mode <= self.high:
            raise ValueError("Triangular bounds must satisfy low <= mode <= high.")
        return self


class ScenarioDefinition(StrictDecisionModel):
    scenario_count: int = Field(default=5000, ge=100, le=10000)
    random_seed: int = 26006
    freight_rate_change_fraction: TriangularAssumption
    bunker_price_change_fraction: TriangularAssumption
    origin_wait_days: TriangularAssumption
    destination_wait_days: TriangularAssumption
    loading_productivity_multiplier: TriangularAssumption
    discharge_productivity_multiplier: TriangularAssumption
    schedule_delay_days: TriangularAssumption
    vessel_availability_probability: float = Field(ge=0, le=1)
    fixed_capacity_reliability: float = Field(ge=0, le=1)
    classification: Literal["SCENARIO_ASSUMPTION"] = "SCENARIO_ASSUMPTION"

    @model_validator(mode="after")
    def positive_productivity(self) -> ScenarioDefinition:
        for item in (
            self.loading_productivity_multiplier,
            self.discharge_productivity_multiplier,
        ):
            if item.low <= 0:
                raise ValueError("Productivity multipliers must remain positive.")
        if self.origin_wait_days.low < 0 or self.destination_wait_days.low < 0:
            raise ValueError("Waiting-time assumptions cannot be negative.")
        if self.schedule_delay_days.low < 0:
            raise ValueError("Schedule-delay assumptions cannot be negative.")
        if self.freight_rate_change_fraction.low <= -1:
            raise ValueError("Freight-rate changes must keep the rate positive.")
        if self.bunker_price_change_fraction.low <= -1:
            raise ValueError("Bunker-price changes must keep bunker cost positive.")
        return self


class MarketRegimeSignal(StrictDecisionModel):
    signal_type: Literal["FREIGHT_MARKET_REGIME_SIGNAL"] = "FREIGHT_MARKET_REGIME_SIGNAL"
    as_of: datetime
    target_date: datetime
    current_index_points: float = Field(gt=0)
    p10_index_points: float = Field(gt=0)
    p25_index_points: float = Field(gt=0)
    p50_index_points: float = Field(gt=0)
    p75_index_points: float = Field(gt=0)
    p90_index_points: float = Field(gt=0)
    promotion_status: Literal["BASELINE_WINNER"] = "BASELINE_WINNER"
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    dataset_doi: str = Field(min_length=1)
    target_use_status: Literal["RESEARCH_EVALUATION_ONLY"] = "RESEARCH_EVALUATION_ONLY"
    unit: Literal["INDEX_POINTS"] = "INDEX_POINTS"
    route_rate_conversion_permitted: Literal[False] = False

    @model_validator(mode="after")
    def validate_signal(self) -> MarketRegimeSignal:
        values = (
            self.p10_index_points,
            self.p25_index_points,
            self.p50_index_points,
            self.p75_index_points,
            self.p90_index_points,
        )
        if values != tuple(sorted(values)):
            raise ValueError("Market-regime quantiles must be ordered.")
        if self.as_of.tzinfo is None or self.target_date.tzinfo is None:
            raise ValueError("Market-regime timestamps must be timezone-aware.")
        if self.target_date <= self.as_of:
            raise ValueError("Market-regime target must follow its as-of time.")
        return self


class MarketRegimeMapping(StrictDecisionModel):
    sensitivity: float = Field(default=0, ge=0)
    maximum_absolute_adjustment_fraction: float = Field(default=0, ge=0, le=1)
    mapping: Literal["CLAMPED_INDEX_MEDIAN_CHANGE_TIMES_SENSITIVITY"] = (
        "CLAMPED_INDEX_MEDIAN_CHANGE_TIMES_SENSITIVITY"
    )
    classification: Literal["POLICY_CONFIGURATION"] = "POLICY_CONFIGURATION"


class ObjectivePolicy(StrictDecisionModel):
    risk_profile: RiskProfile
    cvar95_excess_weight: float = Field(ge=0)
    delay_penalty_usd_per_day: float = Field(ge=0)
    shortfall_penalty_usd_per_mt: float = Field(ge=0)
    conditional_feasibility_penalty_usd: float = Field(ge=0)
    unknown_feasibility_penalty_usd: float = Field(ge=0)
    classification: Literal["POLICY_CONFIGURATION"] = "POLICY_CONFIGURATION"


class DecisionCandidate(StrictDecisionModel):
    candidate_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    name: str = Field(min_length=1)
    origin_location_id: str = Field(min_length=1)
    destination_location_id: str = Field(min_length=1)
    origin_berth_id: str | None = Field(default=None, min_length=1)
    destination_berth_id: str | None = Field(default=None, min_length=1)
    route_id: str | None = Field(default=None, min_length=1)
    route_evidence_status: Literal["MARITIME_ROUTE_APPROXIMATION", "SUPPLIED", "UNKNOWN"]
    vessel_id: UUID | None = None
    vessel_size_class: VesselSizeClass
    contract_structure: ContractStructure
    feasibility_status: FeasibilityStatus
    feasibility_warnings: tuple[str, ...] = ()
    committed_rate_usd_per_mt: float = Field(gt=0)
    open_market_rate_usd_per_mt: float = Field(gt=0)
    base_non_freight_cost_usd: float = Field(ge=0)
    base_bunker_cost_usd: float = Field(ge=0)
    base_sailing_days: float = Field(gt=0)
    base_loading_days: float = Field(ge=0)
    base_discharge_days: float = Field(ge=0)
    time_cost_usd_per_day: float = Field(ge=0)
    maximum_fixation_fraction: float = Field(default=1, ge=0, le=1)
    provenance_status: Literal["OBSERVED", "SCENARIO_ASSUMPTION", "MIXED"] = "SCENARIO_ASSUMPTION"

    @model_validator(mode="after")
    def require_feasibility_warning(self) -> DecisionCandidate:
        if self.origin_location_id == self.destination_location_id:
            raise ValueError("Decision candidate origin and destination must differ.")
        if self.contract_structure == ContractStructure.BAREBOAT:
            raise ValueError("BAREBOAT is outside the decision prototype contract scope.")
        if (
            self.feasibility_status
            in {
                FeasibilityStatus.CONDITIONAL,
                FeasibilityStatus.UNKNOWN,
                FeasibilityStatus.REJECTED,
            }
            and not self.feasibility_warnings
        ):
            raise ValueError("Non-FEASIBLE candidates require explicit feasibility warnings.")
        return self


class CharterDecisionRequest(StrictDecisionModel):
    schema_version: Literal["1.0"] = "1.0"
    request_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    procurement_requirement_id: UUID
    required_cargo_mt: float = Field(gt=0)
    as_of: datetime
    review_at: datetime
    delivery_deadline: datetime
    risk_profile: RiskProfile
    objective_policy: ObjectivePolicy
    scenario: ScenarioDefinition
    candidates: tuple[DecisionCandidate, ...] = Field(min_length=1)
    fixation_fraction_grid: tuple[float, ...] = (0, 0.2, 0.4, 0.6, 0.8, 1)
    cost_threshold_usd: float | None = Field(default=None, gt=0)
    market_regime_signal: MarketRegimeSignal | InternalMarketRegimeSignal | None = None
    market_regime_mapping: MarketRegimeMapping = MarketRegimeMapping()
    assumption_status: Literal["SCENARIO_ASSUMPTION"] = "SCENARIO_ASSUMPTION"
    prototype_warning: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_request(self) -> CharterDecisionRequest:
        for value in (self.as_of, self.review_at, self.delivery_deadline):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Decision timestamps must be timezone-aware.")
        if not self.as_of < self.review_at < self.delivery_deadline:
            raise ValueError("Decision timing must satisfy as_of < review_at < deadline.")
        if self.objective_policy.risk_profile != self.risk_profile:
            raise ValueError("Objective policy must match the selected risk profile.")
        if (
            self.market_regime_signal is not None
            and self.market_regime_signal.as_of > self.as_of
        ):
            raise ValueError("Market-regime signal cannot be newer than decision as-of.")
        if tuple(sorted(set(self.fixation_fraction_grid))) != self.fixation_fraction_grid:
            raise ValueError("Fixation grid must be unique and ascending.")
        if not self.fixation_fraction_grid or any(
            value < 0 or value > 1 for value in self.fixation_fraction_grid
        ):
            raise ValueError("Fixation fractions must lie within [0,1].")
        if 0 not in self.fixation_fraction_grid or 1 not in self.fixation_fraction_grid:
            raise ValueError("Fixation grid must include both WAIT (0) and FIX (1).")
        ids = [item.candidate_id for item in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("Decision candidate identifiers must be unique.")
        return self


class ScenarioSetMetadata(StrictDecisionModel):
    scenario_count: int = Field(gt=0)
    random_seed: int
    generated_at: datetime
    scenario_set_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    distribution_assumptions: ScenarioDefinition
    common_random_numbers: Literal[True] = True


class ScoreDecomposition(StrictDecisionModel):
    expected_cost_usd: float = Field(ge=0)
    cvar95_excess_penalty_usd: float = Field(ge=0)
    delay_penalty_usd: float = Field(ge=0)
    supply_shortfall_penalty_usd: float = Field(ge=0)
    feasibility_penalty_usd: float = Field(ge=0)
    total_objective_usd: float = Field(ge=0)


class StrategyEvaluation(StrictDecisionModel):
    strategy_id: str = Field(min_length=1)
    candidate_id: str = Field(min_length=1)
    candidate_name: str = Field(min_length=1)
    origin_location_id: str
    destination_location_id: str
    origin_berth_id: str | None
    destination_berth_id: str | None
    route_id: str | None
    route_evidence_status: Literal["MARITIME_ROUTE_APPROXIMATION", "SUPPLIED", "UNKNOWN"]
    fixation_fraction: float = Field(ge=0, le=1)
    open_fraction: float = Field(ge=0, le=1)
    fixed_capacity_mt: float = Field(ge=0)
    open_capacity_mt: float = Field(ge=0)
    contract_structure: ContractStructure
    feasibility_status: FeasibilityStatus
    feasibility_warnings: tuple[str, ...]
    expected_total_cost_usd: float = Field(ge=0)
    median_total_cost_usd: float = Field(ge=0)
    p90_total_cost_usd: float = Field(ge=0)
    p95_total_cost_usd: float = Field(ge=0)
    cvar95_total_cost_usd: float = Field(ge=0)
    probability_cost_threshold_exceeded: float | None = Field(default=None, ge=0, le=1)
    late_delivery_probability: float = Field(ge=0, le=1)
    supply_shortfall_probability: float = Field(ge=0, le=1)
    expected_shortfall_mt: float = Field(ge=0)
    expected_waiting_days: float = Field(ge=0)
    expected_waiting_cost_usd: float = Field(ge=0)
    expected_late_days: float = Field(ge=0)
    score: ScoreDecomposition
    scenario_set_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    charter_strategy: CharterStrategy


class CostOfWaiting(StrictDecisionModel):
    candidate_id: str
    expected_benefit_from_waiting_usd: float = Field(ge=0)
    expected_downside_from_waiting_usd: float = Field(ge=0)
    downside_tail_exposure_usd: float = Field(ge=0)
    capacity_schedule_penalty_difference_usd: float
    expected_cost_difference_usd: float
    risk_adjusted_value_of_waiting_usd: float
    interpretation: Literal["POSITIVE_FAVORS_WAIT_NEGATIVE_FAVORS_FIX"] = (
        "POSITIVE_FAVORS_WAIT_NEGATIVE_FAVORS_FIX"
    )


class ExplanationFactor(StrictDecisionModel):
    factor_id: str = Field(min_length=1)
    message: str = Field(min_length=1)
    value: float
    unit: str = Field(min_length=1)


class ScenarioEstimatedImpact(StrictDecisionModel):
    classification: Literal["SCENARIO_ESTIMATED_IMPACT"] = "SCENARIO_ESTIMATED_IMPACT"
    comparison_strategy_id: str
    expected_cost_difference_usd: float
    fixed_usd_exposure_difference: float
    expected_waiting_days_difference: float
    expected_waiting_cost_difference_usd: float
    verified_realized_savings: Literal[False] = False


class CharterDecisionResult(StrictDecisionModel):
    schema_version: Literal["1.0"] = "1.0"
    status: DecisionEngineStatus
    evaluated_strategy_count: int = Field(ge=0)
    decision_use_status: Literal["PROTOTYPE_DECISION_SUPPORT_ONLY"] = (
        "PROTOTYPE_DECISION_SUPPORT_ONLY"
    )
    operationally_executable: Literal[False] = False
    recommendation: DecisionRecommendation | None = None
    fixation_fraction: float | None = Field(default=None, ge=0, le=1)
    open_fraction: float | None = Field(default=None, ge=0, le=1)
    selected_strategy: StrategyEvaluation | None = None
    alternatives: tuple[StrategyEvaluation, ...] = ()
    cost_of_waiting: CostOfWaiting | None = None
    explanation: tuple[ExplanationFactor, ...] = ()
    impact: ScenarioEstimatedImpact | None = None
    scenario_set: ScenarioSetMetadata
    market_regime_signal: MarketRegimeSignal | InternalMarketRegimeSignal | None = None
    forecast_serving: ForecastServingMetadata | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    market_regime_adjustment_fraction: float = 0
    charter_decision: CharterDecision | None = None
    decision_ledger_entry: DecisionLedgerEntry | None = None
    optimizer_version: Literal["charter-decision-enumeration-1.0.0"] = (
        "charter-decision-enumeration-1.0.0"
    )
    assumption_status: Literal["SCENARIO_ASSUMPTION"] = "SCENARIO_ASSUMPTION"
    warnings: tuple[str, ...]

    @model_validator(mode="after")
    def validate_outcome(self) -> CharterDecisionResult:
        if self.status == DecisionEngineStatus.DECIDED:
            if self.evaluated_strategy_count == 0:
                raise ValueError("DECIDED requires at least one evaluated strategy.")
            required = (
                self.recommendation,
                self.fixation_fraction,
                self.open_fraction,
                self.selected_strategy,
                self.cost_of_waiting,
                self.impact,
                self.charter_decision,
                self.decision_ledger_entry,
            )
            if any(item is None for item in required):
                raise ValueError("DECIDED requires a complete quantitative decision result.")
        elif self.evaluated_strategy_count != 0 or any(
            item is not None
            for item in (
                self.recommendation,
                self.fixation_fraction,
                self.selected_strategy,
                self.charter_decision,
            )
        ):
            raise ValueError("NO_EXECUTABLE_STRATEGY cannot contain a recommendation.")
        return self


class ScenarioShockChanges(StrictDecisionModel):
    freight_rate_change_addition: float | None = None
    bunker_price_change_addition: float | None = None
    origin_wait_days_addition: float | None = Field(default=None, ge=0)
    destination_wait_days_addition: float | None = Field(default=None, ge=0)
    loading_productivity_factor: float | None = Field(default=None, gt=0)
    discharge_productivity_factor: float | None = Field(default=None, gt=0)
    vessel_availability_probability_addition: float | None = None
    schedule_delay_days_addition: float | None = Field(default=None, ge=0)


class ShockOverlay(StrictDecisionModel):
    shock_type: ShockType
    changes: ScenarioShockChanges
    classification: Literal["SCENARIO_ASSUMPTION"] = "SCENARIO_ASSUMPTION"
    description: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_change(self) -> ShockOverlay:
        if not self.changes.model_dump(exclude_none=True):
            raise ValueError("A shock overlay must change at least one declared variable.")
        return self


class CharterShockRequest(StrictDecisionModel):
    base_request: CharterDecisionRequest
    shock: ShockOverlay


class CharterShockResult(StrictDecisionModel):
    base_result: CharterDecisionResult
    shocked_result: CharterDecisionResult
    shock_type: ShockType
    changed_variables: tuple[str, ...] = Field(min_length=1)
    decision_changed: bool


class MarketDirectionReplayResult(StrictDecisionModel):
    comparison_type: Literal["MARKET_DIRECTION / REGIME REPLAY"] = (
        "MARKET_DIRECTION / REGIME REPLAY"
    )
    as_of: datetime
    forecast_target_date: datetime
    realized_date: date
    forecast_direction: Literal["UP", "DOWN", "FLAT"]
    realized_direction: Literal["UP", "DOWN", "FLAT"]
    direction_match: bool
    realized_index_points: float = Field(gt=0)
    route_freight_evidence: Literal[False] = False
