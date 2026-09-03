"""
TideForge Domain Models — Market, Forecasting, and Decision
SIH2026 · SIH26006 · Ministry of Steel

MarketObservation, ForecastDistribution, VoyageCandidate,
CharterStrategy, CharterDecision, ActualOutcome, DecisionLedgerEntry.

RULE: Prediction and optimization are separate systems.
RULE: ForecastDistribution must come from the forecasting engine.
RULE: CharterDecision must come from the optimization engine.
RULE: Neither may be produced by an LLM or rule-of-thumb heuristic.
"""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.enums import (
    ContractStructure,
    Currency,
    DecisionRecommendation,
    FeasibilityStatus,
    RiskProfile,
    VesselSizeClass,
)
from domain.provenance import UNKNOWN_PROVENANCE, Provenance

# ── MarketObservation ─────────────────────────────────────────────────────────

class MarketObservation(BaseModel):
    """
    A single observed freight market data point.

    Source: Baltic Exchange indices, Clarksons, Drewry, broker reports, etc.
    RULE: Fabricated rates must never be entered here.
    RULE: Every observation requires provenance.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    observed_at: datetime = Field(description="UTC timestamp of observation.")
    observation_date: date = Field(description="Market date the rate applies to.")

    route_code: str | None = Field(
        default=None,
        description="Baltic Exchange or internal route code (e.g., 'C5', 'C10_14').",
    )
    vessel_size_class: VesselSizeClass = Field(
        description="Vessel size class this rate applies to."
    )
    rate_usd_per_mt: float | None = Field(
        default=None,
        description="Freight rate in USD per metric tonne. None if unknown.",
        gt=0,
    )
    rate_usd_per_day: float | None = Field(
        default=None,
        description="Time charter equivalent rate in USD/day. None if not applicable.",
        gt=0,
    )
    currency: Currency = Field(default=Currency.USD)

    provenance: Provenance = Field(default=UNKNOWN_PROVENANCE)
    notes: str | None = None

    @model_validator(mode="after")
    def validate_at_least_one_rate(self) -> MarketObservation:
        if self.currency != Currency.USD:
            raise ValueError(
                "MarketObservation fields named rate_usd_per_mt/rate_usd_per_day "
                "require currency=USD."
            )
        if self.rate_usd_per_mt is None and self.rate_usd_per_day is None:
            raise ValueError(
                "MarketObservation must have at least one of: "
                "rate_usd_per_mt or rate_usd_per_day."
            )
        return self


# ── ForecastDistribution ──────────────────────────────────────────────────────

class ForecastDistribution(BaseModel):
    """
    A probabilistic freight rate forecast for a future horizon.

    Produced ONLY by the forecasting engine.
    Percentile ordering is validated: p10 <= p25 <= p50 <= p75 <= p90.

    RULE: This model must not be populated from LLM outputs.
    RULE: Accuracy metrics must not be fabricated.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(description="UTC timestamp when forecast was produced.")
    forecast_horizon_date: date = Field(
        description="Date this forecast distribution applies to."
    )

    route_code: str | None = Field(default=None)
    vessel_size_class: VesselSizeClass = Field(
        description="Vessel size class this forecast applies to."
    )
    currency: Currency = Field(default=Currency.USD)

    # Percentile distribution
    p10_usd_per_mt: float = Field(
        description="10th percentile forecast (USD/MT). Low end.", gt=0
    )
    p25_usd_per_mt: float = Field(
        description="25th percentile forecast (USD/MT).", gt=0
    )
    p50_usd_per_mt: float = Field(
        description="50th percentile / median forecast (USD/MT).", gt=0
    )
    p75_usd_per_mt: float = Field(
        description="75th percentile forecast (USD/MT).", gt=0
    )
    p90_usd_per_mt: float = Field(
        description="90th percentile forecast (USD/MT). High end.", gt=0
    )

    # Model metadata — nullable; must NOT be fabricated
    model_id: str | None = Field(
        default=None,
        description="Identifier of the forecasting model version that produced this.",
    )
    model_rmse_usd_per_mt: float | None = Field(
        default=None,
        description=(
            "Out-of-sample RMSE of the forecasting model (USD/MT). "
            "None if not yet evaluated. Must not be fabricated."
        ),
        gt=0,
    )
    random_seed: int | None = Field(
        default=None,
        description="Random seed used in stochastic components for reproducibility.",
    )

    provenance: Provenance = Field(default=UNKNOWN_PROVENANCE)

    @model_validator(mode="after")
    def validate_percentile_ordering(self) -> ForecastDistribution:
        """Percentiles must be non-decreasing: p10 <= p25 <= p50 <= p75 <= p90."""
        if self.currency != Currency.USD:
            raise ValueError(
                "ForecastDistribution fields named *_usd_per_mt require currency=USD."
            )
        ordered = [
            ("p10", self.p10_usd_per_mt),
            ("p25", self.p25_usd_per_mt),
            ("p50", self.p50_usd_per_mt),
            ("p75", self.p75_usd_per_mt),
            ("p90", self.p90_usd_per_mt),
        ]
        for i in range(len(ordered) - 1):
            name_lo, val_lo = ordered[i]
            name_hi, val_hi = ordered[i + 1]
            if val_lo > val_hi:
                raise ValueError(
                    f"Forecast percentile ordering violated: "
                    f"{name_lo}={val_lo:.4f} > {name_hi}={val_hi:.4f}. "
                    f"Percentiles must be non-decreasing."
                )
        return self


# ── VoyageCandidate ───────────────────────────────────────────────────────────

class VoyageCandidate(BaseModel):
    """
    A candidate voyage pairing a vessel with a port-to-port route.

    Does NOT contain economics — those come from the voyage economics engine.
    Does NOT contain a decision — that comes from the optimizer.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    procurement_requirement_id: UUID = Field(
        description="ProcurementRequirement this candidate is evaluated for."
    )
    vessel_id: UUID | None = Field(
        default=None,
        description="Specific vessel UUID if identified; None for size-class-only evaluation.",
    )
    vessel_size_class: VesselSizeClass = Field(
        description="Vessel size class for this candidate."
    )
    load_port_id: UUID = Field(description="Loading port UUID.")
    discharge_port_id: UUID = Field(description="Discharge port UUID.")
    contract_structure: ContractStructure = Field(
        description="Proposed contract structure for this candidate."
    )

    # Feasibility assessment — not yet computed at construction
    feasibility_status: FeasibilityStatus = Field(
        default=FeasibilityStatus.UNKNOWN,
        description="Feasibility of this candidate. UNKNOWN until assessed.",
    )
    feasibility_notes: str | None = Field(
        default=None,
        description="Reason for CONDITIONAL or REJECTED status.",
    )

    # Economics placeholder — computed by voyage economics engine, not here
    estimated_freight_usd_per_mt: float | None = Field(
        default=None,
        description=(
            "Estimated all-in freight cost (USD/MT). "
            "Populated by voyage economics engine, not manually."
        ),
        gt=0,
    )
    probability_of_on_time_delivery: float | None = Field(
        default=None,
        description=(
            "Simulation-engine probability of delivery by the required date. "
            "None until simulation is implemented."
        ),
        ge=0.0,
        le=1.0,
    )

    provenance: Provenance = Field(default=UNKNOWN_PROVENANCE)
    notes: str | None = None


# ── CharterStrategy ───────────────────────────────────────────────────────────

class CharterStrategy(BaseModel):
    """
    A specific chartering strategy for evaluation.

    Defines a portfolio allocation across contract structures.
    Portfolio shares must sum to 1.0.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    name: str = Field(description="Strategy name (e.g., 'Full Spot', '50% COA + 50% Spot').")
    description: str | None = None

    # Portfolio allocation — fractions must be [0,1] and sum to 1.0
    spot_fraction: float = Field(ge=0.0, le=1.0, default=0.0)
    coa_fraction: float = Field(ge=0.0, le=1.0, default=0.0)
    time_charter_fraction: float = Field(ge=0.0, le=1.0, default=0.0)

    risk_profile: RiskProfile = Field(description="Risk profile this strategy targets.")

    @model_validator(mode="after")
    def validate_portfolio_shares_sum_to_one(self) -> CharterStrategy:
        total = self.spot_fraction + self.coa_fraction + self.time_charter_fraction
        if abs(total - 1.0) > 1e-6:
            raise ValueError(
                f"CharterStrategy portfolio shares must sum to 1.0, got {total:.6f}. "
                f"(spot={self.spot_fraction}, coa={self.coa_fraction}, "
                f"time_charter={self.time_charter_fraction})"
            )
        return self


# ── CharterDecision ───────────────────────────────────────────────────────────

class CharterDecision(BaseModel):
    """
    The output of the charter decision engine.

    RULE: Populated ONLY by the optimization engine.
    RULE: must NOT be populated by LLM inference or heuristics.
    RULE: recommendation must be justified by structured rationale, not text generation.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(description="UTC timestamp of decision.")
    procurement_requirement_id: UUID
    recommendation: DecisionRecommendation = Field(
        description="FIX / WAIT / PARTIAL_FIX — from optimizer only."
    )

    # Quantities
    recommended_volume_mt: float | None = Field(
        default=None,
        description=(
            "Recommended volume to fix now (MT). "
            "None for WAIT. May be < required_volume_mt for PARTIAL_FIX."
        ),
        gt=0,
    )

    # Not yet implemented — placeholder structure
    recommended_vessel_id: UUID | None = None
    recommended_port_id: UUID | None = None
    recommended_contract_structure: ContractStructure | None = None

    # Economics — from optimization, not manual entry
    expected_cost_usd_per_mt: float | None = Field(
        default=None,
        description="Optimizer-estimated expected all-in freight cost (USD/MT).",
        gt=0,
    )
    cost_at_risk_p90_usd_per_mt: float | None = Field(
        default=None,
        description="90th percentile freight cost exposure (USD/MT).",
        gt=0,
    )

    # Rationale — structured, not LLM-generated prose
    rationale_key_factors: list[str] = Field(
        default_factory=list,
        description=(
            "Structured list of key decision factors. "
            "Must be derived from quantitative engine outputs."
        ),
    )

    optimizer_version: str | None = None
    random_seed: int | None = None

    provenance: Provenance = Field(default=UNKNOWN_PROVENANCE)


# ── ActualOutcome ─────────────────────────────────────────────────────────────

class ActualOutcome(BaseModel):
    """
    Recorded actual outcome of a charter execution.
    Used for model evaluation and decision ledger auditing.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    decision_id: UUID = Field(description="CharterDecision this outcome relates to.")
    recorded_at: datetime

    actual_freight_usd_per_mt: float | None = Field(
        default=None,
        description="Actual all-in freight cost achieved (USD/MT). None = not yet settled.",
        gt=0,
    )
    actual_volume_mt: float | None = Field(
        default=None,
        description="Actual volume shipped (MT). None = not yet completed.",
        gt=0,
    )
    delivery_date: date | None = Field(
        default=None,
        description="Actual cargo delivery date.",
    )

    notes: str | None = None
    provenance: Provenance = Field(default=UNKNOWN_PROVENANCE)


# ── DecisionLedgerEntry ───────────────────────────────────────────────────────

class DecisionLedgerEntry(BaseModel):
    """
    Immutable ledger record linking requirement → decision → outcome.

    Every chartering decision should produce one ledger entry.
    The ledger is append-only: entries must not be modified after creation.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    created_at: datetime
    procurement_requirement_id: UUID
    decision_id: UUID
    outcome_id: UUID | None = Field(
        default=None,
        description="Linked ActualOutcome UUID. None until outcome is recorded.",
    )

    # Snapshot of key decision parameters for audit
    recommendation_snapshot: DecisionRecommendation
    recommended_volume_mt_snapshot: float | None = Field(default=None, gt=0)
    expected_cost_usd_per_mt_snapshot: float | None = Field(default=None, gt=0)

    notes: str | None = None
