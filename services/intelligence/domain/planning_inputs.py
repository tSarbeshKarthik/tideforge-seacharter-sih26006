"""External planning v2 inputs. Supplied evidence is never inferred from vessel class."""

import math
from datetime import date
from typing import Any, Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import AwareDatetime, Field, model_validator

from domain.cost_scope import CostComponent
from domain.entities import Vessel
from domain.external_planning import ExecutionMode, PlanningModel, PlanningVesselClass
from domain.freight_fixtures import CommercialRateBasis
from domain.procurement import ProcurementRequest


class PlanningEvidence(PlanningModel):
    reference: str = Field(min_length=1)
    available_at: AwareDatetime
    valid_until: AwareDatetime
    quality: Literal["AUTHORITATIVE", "ENTERPRISE", "LICENSED", "SYNTHETIC", "UNKNOWN"]
    operational_use: bool
    assumption: bool

    @model_validator(mode="after")
    def ordered(self) -> "PlanningEvidence":
        if self.valid_until < self.available_at:
            raise ValueError("Reversed evidence validity.")
        return self

    def usable(self, request: ProcurementRequest) -> bool:
        return bool(
            self.available_at <= request.as_of <= self.valid_until
            and self.quality != "UNKNOWN"
            and (
                request.mode != ExecutionMode.OPERATIONAL_DECISION_SUPPORT
                or (self.operational_use and self.quality != "SYNTHETIC")
            )
        )


class Commitment(PlanningModel):
    start: date
    end: date
    location_after: str
    evidence: PlanningEvidence

    @model_validator(mode="after")
    def ordered(self) -> "Commitment":
        if self.end < self.start:
            raise ValueError("Reversed commitment.")
        return self


class VesselPosition(PlanningModel):
    location_id: str
    observed_at: AwareDatetime
    commercially_available_from: date | None
    ballast_speed_knots: float | None = Field(default=None, gt=0)
    ballast_fuel_mt_per_day: float | None = Field(default=None, ge=0)
    bunker_usd_per_mt: float | None = Field(default=None, ge=0)
    evidence: PlanningEvidence


class VesselInput(PlanningModel):
    vessel_id: str = Field(min_length=1)
    vessel_class: PlanningVesselClass
    kind: Literal["ACTUAL", "PLANNING_PROFILE"]
    particulars: Vessel | None = None
    usable_capacity_mt: float | None = Field(default=None, gt=0)
    noncargo_dwt_mt: float | None = Field(default=None, ge=0)
    cubic_capacity_m3: float | None = Field(default=None, gt=0)
    stowage_factor_m3_per_mt: float | None = Field(default=None, gt=0)
    draft_limited_cargo_mt: float | None = Field(default=None, gt=0)
    # Exact performance/turnaround are supplied, never looked up by class.
    loading_days: float | None = Field(default=None, ge=0)
    discharge_days: float | None = Field(default=None, ge=0)
    return_cycle_days: float | None = Field(default=None, gt=0)
    return_ballast_cost_usd: float | None = Field(default=None, ge=0)
    waiting_days: float | None = Field(default=None, ge=0)
    idle_usd_per_day: float | None = Field(default=None, ge=0)
    position: VesselPosition | None = None
    alternative_positions: tuple[VesselPosition, ...] = Field(default=(), max_length=4)
    commitments: tuple[Commitment, ...] = Field(default=(), max_length=50)
    evidence: PlanningEvidence

    @model_validator(mode="before")
    @classmethod
    def deterministic_id(cls, value: Any) -> Any:
        if isinstance(value, dict) and isinstance(value.get("particulars"), dict):
            details = value["particulars"]
            if "id" not in details:
                value = {
                    **value,
                    "particulars": {
                        **details,
                        "id": str(
                            uuid5(NAMESPACE_URL, "tideforge-vessel:" + str(value.get("vessel_id")))
                        ),
                    },
                }
        return value

    @model_validator(mode="after")
    def coherent(self) -> "VesselInput":
        p = self.particulars
        if p and any(
            value is not None and not math.isfinite(value)
            for value in (
                p.deadweight_tonnes,
                p.loa_metres,
                p.beam_metres,
                p.draft_laden_metres,
                p.speed_laden_knots,
                p.fuel_consumption_mt_per_day,
            )
        ):
            raise ValueError("Vessel measurements must be finite.")
        if p and p.size_class.value != self.vessel_class.value:
            raise ValueError("Vessel class mismatch.")
        if self.kind == "PLANNING_PROFILE" and p and p.imo_number:
            raise ValueError("Planning profiles cannot acquire real IMO identities.")
        if p and p.deadweight_tonnes and self.usable_capacity_mt:
            if self.noncargo_dwt_mt is None:
                raise ValueError("Usable capacity requires explicit noncargo DWT allowance.")
            if self.usable_capacity_mt + self.noncargo_dwt_mt > p.deadweight_tonnes:
                raise ValueError("Cargo plus noncargo allowance exceeds DWT.")
        return self


class RouteChoice(PlanningModel):
    origin_location_id: str
    destination_location_id: str
    origin_berth_id: str | None = None
    destination_berth_id: str | None = None
    route_definition_version: str


class CostInput(PlanningModel):
    vessel_id: str
    origin_location_id: str
    destination_location_id: str
    component: CostComponent
    amount_usd: float = Field(ge=0)
    basis: Literal["PER_VOYAGE", "PER_MT", "PER_DAY"]
    evidence: PlanningEvidence


class ReferenceRate(PlanningModel):
    """Explicitly synthetic input; never accepted in operational mode."""

    vessel_class: PlanningVesselClass
    origin_location_id: str
    destination_location_id: str
    fixing_date: date
    usd_per_mt: float = Field(gt=0)
    commercial_basis: CommercialRateBasis
    evidence: PlanningEvidence


class ContractOffer(PlanningModel):
    offer_id: str
    structure: Literal["SHORT_TERM_COA", "MEDIUM_TERM_COA"]
    origin_location_id: str
    destination_location_id: str
    vessel_classes: tuple[PlanningVesselClass, ...] = Field(min_length=1)
    horizon_start: date
    horizon_end: date
    minimum_quantity_mt: float | None = Field(default=None, ge=0)
    maximum_quantity_mt: float | None = Field(default=None, gt=0)
    minimum_voyages: int | None = Field(default=None, ge=1)
    maximum_voyages: int | None = Field(default=None, ge=1)
    minimum_parcel_mt: float | None = Field(default=None, gt=0)
    maximum_parcel_mt: float | None = Field(default=None, gt=0)
    nomination_notice_days: int | None = Field(default=None, ge=0)
    nomination_rule: Literal["SUPPLIED_LOADING_SLOTS"] | None = None
    price_fixed_fraction: float | None = Field(default=None, ge=0, le=1)
    fixed_rate_usd_per_mt: float | None = Field(default=None, gt=0)
    # Only formula supported in v2: route fixture-rate forecast * multiplier + spread.
    floating_multiplier: float | None = Field(default=None, ge=0)
    floating_spread_usd_per_mt: float | None = None
    capacity_assured_fraction: float | None = Field(default=None, ge=0, le=1)
    cancellation_usd_per_mt: float | None = Field(default=None, ge=0)
    shortfall_usd_per_mt: float | None = Field(default=None, ge=0)
    flexibility: str | None = None
    commercial_basis: CommercialRateBasis
    evidence: PlanningEvidence

    @model_validator(mode="after")
    def ordered(self) -> "ContractOffer":
        if self.horizon_start > self.horizon_end:
            raise ValueError("Reversed contract horizon.")
        for low, high in [
            (self.minimum_quantity_mt, self.maximum_quantity_mt),
            (self.minimum_voyages, self.maximum_voyages),
            (self.minimum_parcel_mt, self.maximum_parcel_mt),
        ]:
            if low is not None and high is not None and low > high:
                raise ValueError("Reversed contract bounds.")
        return self

    def complete(self) -> bool:
        required = (
            self.minimum_quantity_mt,
            self.maximum_quantity_mt,
            self.minimum_voyages,
            self.maximum_voyages,
            self.minimum_parcel_mt,
            self.maximum_parcel_mt,
            self.nomination_notice_days,
            self.nomination_rule,
            self.price_fixed_fraction,
            self.capacity_assured_fraction,
            self.cancellation_usd_per_mt,
            self.shortfall_usd_per_mt,
            self.flexibility,
        )
        return (
            all(x is not None for x in required)
            and (self.price_fixed_fraction == 0 or self.fixed_rate_usd_per_mt is not None)
            and (
                self.price_fixed_fraction == 1
                or (
                    self.floating_multiplier is not None
                    and self.floating_spread_usd_per_mt is not None
                )
            )
        )


class DemandPeriod(PlanningModel):
    due_date: date
    quantity_mt: float = Field(gt=0)


class CargoSchedule(PlanningModel):
    schema_version: Literal["2.0"] = "2.0"
    periods: tuple[DemandPeriod, ...] = Field(min_length=1, max_length=100)
    initial_inventory_mt: float | None = Field(default=None, ge=0)
    minimum_inventory_mt: float | None = Field(default=None, ge=0)
    maximum_inventory_mt: float | None = Field(default=None, gt=0)
    evidence: PlanningEvidence

    @model_validator(mode="after")
    def coherent(self) -> "CargoSchedule":
        if len({p.due_date for p in self.periods}) != len(self.periods):
            raise ValueError("Duplicate demand date.")
        if self.initial_inventory_mt is None and (
            self.minimum_inventory_mt is not None or self.maximum_inventory_mt is not None
        ):
            raise ValueError("Inventory bounds require initial inventory.")
        if (
            self.maximum_inventory_mt is not None
            and self.minimum_inventory_mt is not None
            and self.minimum_inventory_mt > self.maximum_inventory_mt
        ):
            raise ValueError("Reversed inventory bounds.")
        return self


ScenarioDimension = Literal[
    "FREIGHT_MULTIPLIER",
    "BUNKER_MULTIPLIER",
    "WAITING_DAYS",
    "PRODUCTIVITY_MULTIPLIER",
    "AVAILABILITY_FRACTION",
    "DELAY_DAYS",
    "DEMAND_MULTIPLIER",
    "DISRUPTION_DAYS",
]


class ScenarioVariable(PlanningModel):
    variable_id: str
    dimension: ScenarioDimension
    route_key: str | None = None
    date_from: date
    date_to: date
    values: tuple[float, ...] = Field(min_length=1, max_length=100)
    probabilities: tuple[float, ...] = Field(min_length=1, max_length=100)
    dependence_group: str  # same group = common uniform quantile; other groups independent
    calibration: Literal["ASSUMPTION", "STRESS", "CALIBRATED"]
    evidence: PlanningEvidence

    @model_validator(mode="after")
    def valid(self) -> "ScenarioVariable":
        if (
            len(self.values) != len(self.probabilities)
            or any(p <= 0 for p in self.probabilities)
            or abs(sum(self.probabilities) - 1) > 1e-9
            or self.date_from > self.date_to
            or any(x < 0 for x in self.values)
        ):
            raise ValueError("Invalid discrete distribution.")
        if self.dimension == "PRODUCTIVITY_MULTIPLIER" and min(self.values) <= 0:
            raise ValueError("Productivity must be positive.")
        if self.dimension == "AVAILABILITY_FRACTION" and max(self.values) > 1:
            raise ValueError("Availability must be a fraction.")
        if self.calibration == "CALIBRATED" and (
            self.evidence.assumption or self.evidence.quality == "SYNTHETIC"
        ):
            raise ValueError("Assumptions cannot claim calibration.")
        return self


class JointScenarioConfig(PlanningModel):
    version: Literal["external-joint-2.0"] = "external-joint-2.0"
    seed: int = Field(ge=0, le=2**32 - 1)
    count: int = Field(default=5000, ge=20, le=20000)
    variables: tuple[ScenarioVariable, ...] = Field(default=(), max_length=40)
    deterministic_assumption: PlanningEvidence | None = None
    dependence_calibration: Literal["ASSUMPTION", "CALIBRATED"] = "ASSUMPTION"
    dependence_evidence: PlanningEvidence | None = None

    @model_validator(mode="after")
    def unique(self) -> "JointScenarioConfig":
        if self.dependence_calibration == "CALIBRATED" and (
            self.dependence_evidence is None
            or self.dependence_evidence.assumption
            or self.dependence_evidence.quality in ("UNKNOWN", "SYNTHETIC")
        ):
            raise ValueError("Calibrated joint dependence requires non-assumption evidence.")
        if len({v.variable_id for v in self.variables}) != len(self.variables):
            raise ValueError("Duplicate scenario variable.")
        for i, a in enumerate(self.variables):
            for b in self.variables[i + 1 :]:
                if (
                    a.dimension == b.dimension
                    and (a.route_key == b.route_key or a.route_key is None or b.route_key is None)
                    and a.date_from <= b.date_to
                    and b.date_from <= a.date_to
                ):
                    raise ValueError("Ambiguous overlapping scenario variables.")
        return self


class PlanningPolicy(PlanningModel):
    version: Literal["external-risk-2.0"] = "external-risk-2.0"
    economic_tail_weight: float = Field(ge=0)
    monetized_tail_weight: float = Field(ge=0)
    shortage_usd_per_mt: float | None = Field(default=None, ge=0)
    late_usd_per_mt_day: float | None = Field(default=None, ge=0)
    allow_unresolved_research: bool = False
    unresolved_penalty_usd: float | None = Field(default=None, ge=0)
    maximum_shortfall_probability: float = Field(default=1, ge=0, le=1)
    maximum_storage_violation_probability: float = Field(default=0, ge=0, le=1)
    maximum_late_probability: float = Field(default=1, ge=0, le=1)
    maximum_states: int = Field(default=10000, ge=1, le=100000)
    maximum_evaluations: int = Field(default=10000, ge=1, le=100000)
    timeout_seconds: float = Field(default=30, gt=0, le=120)
    evidence: PlanningEvidence

    @model_validator(mode="after")
    def coherent(self) -> "PlanningPolicy":
        if self.allow_unresolved_research and self.unresolved_penalty_usd is None:
            raise ValueError("Unresolved research comparison requires an explicit penalty.")
        if self.monetized_tail_weight and (
            self.shortage_usd_per_mt is None or self.late_usd_per_mt_day is None
        ):
            raise ValueError("Monetized risk requires explicit penalty assumptions.")
        return self


class ProcurementPlanRequest(PlanningModel):
    schema_version: Literal["2.0"] = "2.0"
    procurement: ProcurementRequest
    vessels: tuple[VesselInput, ...] = Field(default=(), max_length=20)
    alternative_routes: tuple[RouteChoice, ...] = Field(default=(), max_length=20)
    loading_dates: tuple[date, ...] = Field(default=(), max_length=30)
    review_dates: tuple[date, ...] = Field(default=(), max_length=10)
    quantity_step_mt: float = Field(gt=0)
    maximum_voyages: int = Field(default=6, ge=1, le=12)
    spot_fixation_fractions: tuple[float, ...] = Field(
        default=(0.0, 0.5, 1.0), max_length=11
    )
    offers: tuple[ContractOffer, ...] = Field(default=(), max_length=10)
    costs: tuple[CostInput, ...] = Field(default=(), max_length=200)
    reference_rates: tuple[ReferenceRate, ...] = Field(default=(), max_length=200)
    cargo_schedule: CargoSchedule | None = None
    scenarios: JointScenarioConfig | None = None
    policy: PlanningPolicy

    @model_validator(mode="after")
    def coherent(self) -> "ProcurementPlanRequest":
        p = self.procurement
        if (p.contract_horizon_end - p.as_of.date()).days > 730:
            raise ValueError("External planning horizon is bounded to 730 days.")
        if p.commercial_basis.contract_type.value != "SPOT":
            raise ValueError(
                "Procurement comparison requires a SPOT basis and separate COA offers."
            )
        if any(not 0 <= f <= 1 for f in self.spot_fixation_fractions):
            raise ValueError("Fixation must be a fraction.")
        if not {0.0, 1.0}.issubset(self.spot_fixation_fractions):
            raise ValueError("Full-fix and floating benchmark fractions are required.")
        if any(
            not p.shipment_window_start <= d <= p.shipment_window_end for d in self.loading_dates
        ):
            raise ValueError("Loading date outside shipment window.")
        if any(not p.as_of.date() < d <= p.shipment_window_end for d in self.review_dates):
            raise ValueError("Review dates must be future and inside shipment window.")
        for ids in [
            [v.vessel_id for v in self.vessels],
            [o.offer_id for o in self.offers],
            [d.isoformat() for d in self.loading_dates],
            [d.isoformat() for d in self.review_dates],
        ]:
            if len(ids) != len(set(ids)):
                raise ValueError("Duplicated planning identities/dates.")
        imos = [
            v.particulars.imo_number
            for v in self.vessels
            if v.particulars and v.particulars.imo_number
        ]
        if len(imos) != len(set(imos)):
            raise ValueError("Same physical vessel cannot be duplicated.")
        if self.cargo_schedule and any(
            not p.as_of.date() <= x.due_date <= p.contract_horizon_end
            for x in self.cargo_schedule.periods
        ):
            raise ValueError("Demand outside planning horizon.")
        return self
