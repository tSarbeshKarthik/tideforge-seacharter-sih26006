"""Strongly typed contracts for deterministic voyage economics.

The calculated output is an implied voyage economic cost, never a quoted or
forecast market freight rate. Unknown inputs remain absent and are reported.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.entities import Vessel
from domain.enums import CommodityType, Currency, FeasibilityStatus
from domain.freight_forecasting import FreightMarketObservation, FreightRoute
from domain.provenance import Provenance


class StrictEconomicsModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class DistanceBasis(StrEnum):
    MARITIME_ROUTE = "MARITIME_ROUTE"
    MARITIME_ROUTE_APPROXIMATION = "MARITIME_ROUTE_APPROXIMATION"
    GEODESIC_APPROXIMATION = "GEODESIC_APPROXIMATION"


class FuelType(StrEnum):
    VLSFO = "VLSFO"
    MGO_MDO = "MGO_MDO"
    OTHER = "OTHER"


class FuelOperatingMode(StrEnum):
    BALLAST_SAILING = "BALLAST_SAILING"
    LADEN_SAILING = "LADEN_SAILING"
    PORT_IDLE = "PORT_IDLE"
    PORT_WORKING = "PORT_WORKING"


class FuelActivity(StrEnum):
    BALLAST_SEA = "BALLAST_SEA"
    LADEN_SEA = "LADEN_SEA"
    LOADING = "LOADING"
    DISCHARGING = "DISCHARGING"
    LOADING_WAIT = "LOADING_WAIT"
    DISCHARGE_WAIT = "DISCHARGE_WAIT"
    OTHER_PORT_WAIT = "OTHER_PORT_WAIT"


class VoyageCharterStructure(StrEnum):
    VOYAGE_CHARTER = "VOYAGE_CHARTER"
    TIME_CHARTER = "TIME_CHARTER"
    CONTRACT_OF_AFFREIGHTMENT = "CONTRACT_OF_AFFREIGHTMENT"
    UNKNOWN = "UNKNOWN"


class HireDaysMethod(StrEnum):
    EXPLICIT_CONTRACT_PERIOD = "EXPLICIT_CONTRACT_PERIOD"
    DERIVED_TOTAL_VOYAGE = "DERIVED_TOTAL_VOYAGE"
    DERIVED_EXCLUDING_BALLAST = "DERIVED_EXCLUDING_BALLAST"


class CostSectionType(StrEnum):
    ORIGIN_PORT = "ORIGIN_PORT"
    DESTINATION_PORT = "DESTINATION_PORT"
    TRANSIT = "TRANSIT"
    COMMERCIAL_ADJUSTMENTS = "COMMERCIAL_ADJUSTMENTS"
    OTHER = "OTHER"


class CostCoverageStatus(StrEnum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"


class CostCategory(StrEnum):
    HIRE = "HIRE"
    BALLAST_BUNKER = "BALLAST_BUNKER"
    LADEN_BUNKER = "LADEN_BUNKER"
    PORT_WORKING_BUNKER = "PORT_WORKING_BUNKER"
    WAITING_BUNKER = "WAITING_BUNKER"
    PORT_DUES = "PORT_DUES"
    BERTH_CHARGES = "BERTH_CHARGES"
    PILOTAGE = "PILOTAGE"
    TOWAGE = "TOWAGE"
    AGENCY = "AGENCY"
    STEVEDORING = "STEVEDORING"
    OTHER_PORT_COST = "OTHER_PORT_COST"
    CANAL_TRANSIT = "CANAL_TRANSIT"
    DEMURRAGE = "DEMURRAGE"
    DESPATCH = "DESPATCH"
    OTHER_EXPLICIT_COST = "OTHER_EXPLICIT_COST"


class CostDirection(StrEnum):
    CHARGE = "CHARGE"
    CREDIT = "CREDIT"


class EconomicsCompletenessStatus(StrEnum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNRESOLVED = "UNRESOLVED"


class AssumptionClass(StrEnum):
    AUTHORITATIVE = "AUTHORITATIVE"
    OBSERVED = "OBSERVED"
    USER_SUPPLIED = "USER_SUPPLIED"
    MODEL_ESTIMATED = "MODEL_ESTIMATED"
    SCENARIO = "SCENARIO"
    SCENARIO_ASSUMPTION = "SCENARIO_ASSUMPTION"
    SYNTHETIC = "SYNTHETIC"
    UNKNOWN = "UNKNOWN"


class DeliveredTonnageBasis(StrEnum):
    PARCEL_TONNAGE = "PARCEL_TONNAGE"
    EXPLICIT_DELIVERED_TONNAGE = "EXPLICIT_DELIVERED_TONNAGE"


class TimelineComponent(StrEnum):
    BALLAST_SEA = "BALLAST_SEA"
    LADEN_SEA = "LADEN_SEA"
    LOADING = "LOADING"
    DISCHARGE = "DISCHARGE"
    LOADING_WAIT = "LOADING_WAIT"
    DISCHARGE_WAIT = "DISCHARGE_WAIT"
    OTHER_PORT_WAIT = "OTHER_PORT_WAIT"
    TOTAL_VOYAGE = "TOTAL_VOYAGE"


class VoyageLocation(StrictEconomicsModel):
    location_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    name: str = Field(min_length=1)
    port_id: str | None = None
    terminal_id: str | None = None
    berth_id: str | None = None


class EconomicsAssumption(StrictEconomicsModel):
    assumption_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    label: str = Field(min_length=1)
    classification: AssumptionClass
    value_description: str = Field(min_length=1)
    provenance: Provenance
    notes: str | None = None

    @model_validator(mode="after")
    def validate_synthetic_label(self) -> EconomicsAssumption:
        synthetic_classes = {
            AssumptionClass.SYNTHETIC,
            AssumptionClass.SCENARIO_ASSUMPTION,
        }
        if self.classification in synthetic_classes and not self.provenance.is_synthetic:
            raise ValueError(
                f"{self.classification.value} assumptions require synthetic provenance."
            )
        if self.provenance.is_synthetic and self.classification not in synthetic_classes:
            raise ValueError(
                "Synthetic provenance must remain visibly classified as SYNTHETIC or "
                "SCENARIO_ASSUMPTION."
            )
        return self


class SeaDistance(StrictEconomicsModel):
    nautical_miles: Decimal = Field(gt=0)
    basis: DistanceBasis
    input_reference: str = Field(min_length=1)
    provenance: Provenance


class VesselSpeed(StrictEconomicsModel):
    knots: Decimal = Field(gt=0)
    input_reference: str = Field(min_length=1)
    provenance: Provenance


class SeaLegInput(StrictEconomicsModel):
    distance: SeaDistance
    speed: VesselSpeed


class HandlingRate(StrictEconomicsModel):
    metric_tonnes_per_hour: Decimal = Field(gt=0)
    input_reference: str = Field(min_length=1)
    provenance: Provenance


class ExplicitDuration(StrictEconomicsModel):
    hours: Decimal = Field(ge=0)
    input_reference: str = Field(min_length=1)
    provenance: Provenance


class FuelConsumptionRate(StrictEconomicsModel):
    operating_mode: FuelOperatingMode
    fuel_type: FuelType
    other_fuel_name: str | None = None
    metric_tonnes_per_day: Decimal = Field(gt=0)
    input_reference: str = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def validate_other_fuel(self) -> FuelConsumptionRate:
        if (self.fuel_type == FuelType.OTHER) != (self.other_fuel_name is not None):
            raise ValueError(
                "OTHER fuel requires a name; standard fuel types must not override it."
            )
        return self

    @property
    def fuel_key(self) -> tuple[FuelType, str | None]:
        return self.fuel_type, self.other_fuel_name


class FuelConsumptionProfile(StrictEconomicsModel):
    rates: tuple[FuelConsumptionRate, ...] = Field(min_length=1)
    is_complete_for_vessel: bool

    @model_validator(mode="after")
    def validate_unique_rates(self) -> FuelConsumptionProfile:
        keys = [(item.operating_mode, item.fuel_key) for item in self.rates]
        if len(keys) != len(set(keys)):
            raise ValueError("Fuel consumption rates must be unique by mode and fuel type.")
        return self


class BunkerPrice(StrictEconomicsModel):
    fuel_type: FuelType
    other_fuel_name: str | None = None
    amount_per_metric_tonne: Decimal = Field(gt=0)
    currency: Currency
    unit: Literal["CURRENCY_PER_METRIC_TONNE"] = "CURRENCY_PER_METRIC_TONNE"
    as_of: datetime
    input_reference: str = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def validate_price(self) -> BunkerPrice:
        if self.as_of.tzinfo is None or self.as_of.utcoffset() is None:
            raise ValueError("Bunker-price as-of timestamp must be timezone-aware.")
        if (self.fuel_type == FuelType.OTHER) != (self.other_fuel_name is not None):
            raise ValueError(
                "OTHER fuel requires a name; standard fuel types must not override it."
            )
        return self

    @property
    def fuel_key(self) -> tuple[FuelType, str | None]:
        return self.fuel_type, self.other_fuel_name


class TimeCharterHireInput(StrictEconomicsModel):
    amount_per_day: Decimal = Field(gt=0)
    currency: Currency
    unit: Literal["CURRENCY_PER_DAY"] = "CURRENCY_PER_DAY"
    days_method: HireDaysMethod
    explicit_applicable_days: Decimal | None = Field(default=None, gt=0)
    ballast_positioning_included: bool
    input_reference: str = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def validate_days_semantics(self) -> TimeCharterHireInput:
        if self.days_method == HireDaysMethod.EXPLICIT_CONTRACT_PERIOD:
            if self.explicit_applicable_days is None:
                raise ValueError("Explicit contract-period hire requires applicable days.")
        elif self.explicit_applicable_days is not None:
            raise ValueError("Derived hire-day methods must not supply explicit applicable days.")
        if (
            self.days_method == HireDaysMethod.DERIVED_TOTAL_VOYAGE
            and not self.ballast_positioning_included
        ):
            raise ValueError("Total-voyage hire days include ballast positioning when present.")
        if (
            self.days_method == HireDaysMethod.DERIVED_EXCLUDING_BALLAST
            and self.ballast_positioning_included
        ):
            raise ValueError("Excluding-ballast hire days cannot include ballast positioning.")
        return self


class CoaVoyageContext(StrictEconomicsModel):
    agreement_reference: str = Field(min_length=1)
    voyage_reference: str = Field(min_length=1)
    input_reference: str = Field(min_length=1)
    provenance: Provenance
    notes: str | None = None


class ExplicitCostInput(StrictEconomicsModel):
    cost_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    category: CostCategory
    description: str = Field(min_length=1)
    amount: Decimal = Field(gt=0)
    currency: Currency
    direction: CostDirection = CostDirection.CHARGE
    calculation_method: str = Field(min_length=1)
    input_references: tuple[str, ...] = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def validate_direction(self) -> ExplicitCostInput:
        if self.category == CostCategory.DESPATCH and self.direction != CostDirection.CREDIT:
            raise ValueError("Despatch must be represented as a credit.")
        if self.category == CostCategory.DEMURRAGE and self.direction != CostDirection.CHARGE:
            raise ValueError("Demurrage must be represented as a charge.")
        return self


class CostSectionInput(StrictEconomicsModel):
    section_type: CostSectionType
    coverage_status: CostCoverageStatus
    lines: tuple[ExplicitCostInput, ...] = ()
    explicit_zero_confirmed: bool = False
    input_reference: str = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def validate_coverage(self) -> CostSectionInput:
        if self.coverage_status == CostCoverageStatus.COMPLETE:
            if not self.lines and not self.explicit_zero_confirmed:
                raise ValueError(
                    "A complete empty cost section requires explicit zero confirmation."
                )
        elif self.explicit_zero_confirmed:
            raise ValueError("Explicit zero confirmation is valid only for COMPLETE sections.")
        if self.coverage_status == CostCoverageStatus.PARTIAL and not self.lines:
            raise ValueError("A PARTIAL cost section must contain at least one known line.")
        if self.coverage_status == CostCoverageStatus.UNKNOWN and self.lines:
            raise ValueError("An UNKNOWN cost section must not contain asserted cost lines.")
        line_ids = [item.cost_id for item in self.lines]
        if len(line_ids) != len(set(line_ids)):
            raise ValueError("Cost identifiers must be unique within a section.")
        allowed_categories = {
            CostSectionType.ORIGIN_PORT: {
                CostCategory.PORT_DUES,
                CostCategory.BERTH_CHARGES,
                CostCategory.PILOTAGE,
                CostCategory.TOWAGE,
                CostCategory.AGENCY,
                CostCategory.STEVEDORING,
                CostCategory.OTHER_PORT_COST,
            },
            CostSectionType.DESTINATION_PORT: {
                CostCategory.PORT_DUES,
                CostCategory.BERTH_CHARGES,
                CostCategory.PILOTAGE,
                CostCategory.TOWAGE,
                CostCategory.AGENCY,
                CostCategory.STEVEDORING,
                CostCategory.OTHER_PORT_COST,
            },
            CostSectionType.TRANSIT: {CostCategory.CANAL_TRANSIT},
            CostSectionType.COMMERCIAL_ADJUSTMENTS: {
                CostCategory.DEMURRAGE,
                CostCategory.DESPATCH,
            },
            CostSectionType.OTHER: {CostCategory.OTHER_EXPLICIT_COST},
        }
        if any(item.category not in allowed_categories[self.section_type] for item in self.lines):
            raise ValueError("Cost-line category is incompatible with its declared section.")
        return self


class FeasibilityAssessmentReference(StrictEconomicsModel):
    assessment_id: str = Field(min_length=1)
    location_id: str = Field(min_length=1)
    status: FeasibilityStatus
    notes: tuple[str, ...] = ()
    provenance: Provenance


class VoyageEconomicsRequest(StrictEconomicsModel):
    schema_version: Literal["1.0"] = "1.0"
    voyage_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    voyage_reference: str = Field(min_length=1)
    calculation_as_of: datetime
    vessel: Vessel
    commodity: CommodityType
    parcel_tonnage_mt: Decimal = Field(gt=0)
    delivered_tonnage_basis: DeliveredTonnageBasis = DeliveredTonnageBasis.PARCEL_TONNAGE
    explicit_delivered_tonnage_mt: Decimal | None = Field(default=None, gt=0)
    origin: VoyageLocation
    destination: VoyageLocation
    ballast_origin: VoyageLocation | None = None
    route: FreightRoute
    laden_leg: SeaLegInput
    ballast_leg: SeaLegInput | None = None
    loading_rate: HandlingRate | None = None
    discharge_rate: HandlingRate | None = None
    loading_wait: ExplicitDuration | None = None
    discharge_wait: ExplicitDuration | None = None
    other_port_wait: ExplicitDuration | None = None
    charter_structure: VoyageCharterStructure
    currency: Currency
    fuel_consumption: FuelConsumptionProfile | None = None
    bunker_prices: tuple[BunkerPrice, ...] = ()
    time_charter_hire: TimeCharterHireInput | None = None
    coa_context: CoaVoyageContext | None = None
    cost_sections: tuple[CostSectionInput, ...] = ()
    feasibility_assessments: tuple[FeasibilityAssessmentReference, ...] = Field(min_length=1)
    assumptions: tuple[EconomicsAssumption, ...] = Field(min_length=1)
    quoted_market_freight: FreightMarketObservation | None = None
    provenance: Provenance

    @model_validator(mode="after")
    def validate_request(self) -> VoyageEconomicsRequest:
        if self.calculation_as_of.tzinfo is None or self.calculation_as_of.utcoffset() is None:
            raise ValueError("calculation_as_of must be timezone-aware.")
        if self.origin.location_id != self.route.origin.location_id:
            raise ValueError("Voyage origin must match the stable route origin.")
        if self.destination.location_id != self.route.destination.location_id:
            raise ValueError("Voyage destination must match the stable route destination.")
        if self.route.commodities and self.commodity not in self.route.commodities:
            raise ValueError("Voyage commodity is not applicable to the selected route.")
        if self.route.vessel_classes and self.vessel.size_class not in self.route.vessel_classes:
            raise ValueError("Vessel class is not applicable to the selected route.")
        if (self.ballast_origin is None) != (self.ballast_leg is None):
            raise ValueError(
                "Ballast origin and ballast leg must either both be supplied or both absent."
            )
        if self.delivered_tonnage_basis == DeliveredTonnageBasis.PARCEL_TONNAGE:
            if self.explicit_delivered_tonnage_mt is not None:
                raise ValueError(
                    "Parcel-tonnage basis must not supply a separate delivered tonnage."
                )
        elif self.explicit_delivered_tonnage_mt is None:
            raise ValueError("Explicit delivered-tonnage basis requires delivered tonnage.")
        if self.charter_structure == VoyageCharterStructure.TIME_CHARTER:
            pass
        elif self.time_charter_hire is not None:
            raise ValueError("Time-charter hire is valid only for TIME_CHARTER requests.")
        if self.charter_structure == VoyageCharterStructure.CONTRACT_OF_AFFREIGHTMENT:
            pass
        elif self.coa_context is not None:
            raise ValueError("COA context is valid only for CONTRACT_OF_AFFREIGHTMENT requests.")
        currencies = [item.currency for item in self.bunker_prices]
        if self.time_charter_hire is not None:
            currencies.append(self.time_charter_hire.currency)
        currencies.extend(line.currency for section in self.cost_sections for line in section.lines)
        if any(currency != self.currency for currency in currencies):
            raise ValueError("Currency mismatch: Phase D1 never performs implicit FX conversion.")
        if any(item.as_of > self.calculation_as_of for item in self.bunker_prices):
            raise ValueError("A bunker price dated after calculation_as_of would leak future data.")
        fuel_keys = [item.fuel_key for item in self.bunker_prices]
        if len(fuel_keys) != len(set(fuel_keys)):
            raise ValueError("Bunker prices must be unique by fuel type.")
        section_types = [item.section_type for item in self.cost_sections]
        if len(section_types) != len(set(section_types)):
            raise ValueError("Cost sections must be unique by section type.")
        cost_ids = [line.cost_id for section in self.cost_sections for line in section.lines]
        if len(cost_ids) != len(set(cost_ids)):
            raise ValueError("Cost identifiers must be unique across the request.")
        assumption_ids = [item.assumption_id for item in self.assumptions]
        if len(assumption_ids) != len(set(assumption_ids)):
            raise ValueError("Assumption identifiers must be unique.")
        known_refs = set(assumption_ids)
        used_refs = self._used_input_references()
        undeclared = sorted(used_refs - known_refs)
        if undeclared:
            raise ValueError(
                f"Every economic input must reference a declared assumption: {undeclared}"
            )
        assumptions_by_id = {item.assumption_id: item for item in self.assumptions}
        for reference, provenance in self.referenced_provenance():
            linked_assumption = assumptions_by_id.get(reference)
            if linked_assumption is None:
                continue
            assumption_is_synthetic = linked_assumption.classification in {
                AssumptionClass.SYNTHETIC,
                AssumptionClass.SCENARIO_ASSUMPTION,
            }
            if provenance.is_synthetic != assumption_is_synthetic:
                raise ValueError(
                    "Direct datum synthetic status must match its assumption classification."
                )
        if self.quoted_market_freight is not None:
            if self.quoted_market_freight.route_id != self.route.route_id:
                raise ValueError("Quoted market freight must match the voyage route.")
        return self

    def _used_input_references(self) -> set[str]:
        refs = {
            self.laden_leg.distance.input_reference,
            self.laden_leg.speed.input_reference,
        }
        if self.ballast_leg is not None:
            refs.update(
                (
                    self.ballast_leg.distance.input_reference,
                    self.ballast_leg.speed.input_reference,
                )
            )
        for item in (
            self.loading_rate,
            self.discharge_rate,
            self.loading_wait,
            self.discharge_wait,
            self.other_port_wait,
            self.time_charter_hire,
            self.coa_context,
        ):
            if item is not None:
                refs.add(item.input_reference)
        if self.fuel_consumption is not None:
            refs.update(item.input_reference for item in self.fuel_consumption.rates)
        refs.update(item.input_reference for item in self.bunker_prices)
        for section in self.cost_sections:
            refs.add(section.input_reference)
            for line in section.lines:
                refs.update(line.input_references)
        return refs

    def referenced_provenance(self) -> tuple[tuple[str, Provenance], ...]:
        """Return direct datum provenance keyed by its declared input reference."""
        items: list[tuple[str, Provenance]] = [
            (self.laden_leg.distance.input_reference, self.laden_leg.distance.provenance),
            (self.laden_leg.speed.input_reference, self.laden_leg.speed.provenance),
        ]
        if self.ballast_leg is not None:
            items.extend(
                (
                    (
                        self.ballast_leg.distance.input_reference,
                        self.ballast_leg.distance.provenance,
                    ),
                    (
                        self.ballast_leg.speed.input_reference,
                        self.ballast_leg.speed.provenance,
                    ),
                )
            )
        for item in (
            self.loading_rate,
            self.discharge_rate,
            self.loading_wait,
            self.discharge_wait,
            self.other_port_wait,
            self.time_charter_hire,
            self.coa_context,
        ):
            if item is not None:
                items.append((item.input_reference, item.provenance))
        if self.fuel_consumption is not None:
            items.extend(
                (item.input_reference, item.provenance)
                for item in self.fuel_consumption.rates
            )
        items.extend((item.input_reference, item.provenance) for item in self.bunker_prices)
        for section in self.cost_sections:
            items.append((section.input_reference, section.provenance))
            for line in section.lines:
                items.extend((reference, line.provenance) for reference in line.input_references)
        items.extend(
            (f"feasibility:{item.assessment_id}", item.provenance)
            for item in self.feasibility_assessments
        )
        items.append(("request", self.provenance))
        return tuple(items)


class TimelineCalculationLine(StrictEconomicsModel):
    component: TimelineComponent
    duration_days: Decimal = Field(ge=0)
    calculation_method: str = Field(min_length=1)
    input_references: tuple[str, ...] = Field(min_length=1)


class VoyageTimeline(StrictEconomicsModel):
    ballast_sea_days: Decimal | None = Field(default=None, ge=0)
    laden_sea_days: Decimal = Field(ge=0)
    loading_days: Decimal | None = Field(default=None, ge=0)
    discharge_days: Decimal | None = Field(default=None, ge=0)
    loading_wait_days: Decimal | None = Field(default=None, ge=0)
    discharge_wait_days: Decimal | None = Field(default=None, ge=0)
    other_port_wait_days: Decimal | None = Field(default=None, ge=0)
    total_voyage_days: Decimal | None = Field(default=None, ge=0)
    calculation_lineage: tuple[TimelineCalculationLine, ...]


class FuelCostLine(StrictEconomicsModel):
    activity: FuelActivity
    operating_mode: FuelOperatingMode
    fuel_type: FuelType
    other_fuel_name: str | None = None
    duration_days: Decimal = Field(ge=0)
    consumption_rate_mt_per_day: Decimal = Field(gt=0)
    quantity_metric_tonnes: Decimal = Field(ge=0)
    bunker_price_per_metric_tonne: Decimal = Field(gt=0)
    cost_amount: Decimal = Field(ge=0)
    currency: Currency
    input_references: tuple[str, ...] = Field(min_length=1)


class VoyageCostLine(StrictEconomicsModel):
    cost_line_id: str = Field(min_length=1)
    category: CostCategory
    description: str = Field(min_length=1)
    amount: Decimal = Field(ge=0)
    currency: Currency
    direction: CostDirection
    calculation_method: str = Field(min_length=1)
    input_references: tuple[str, ...] = Field(min_length=1)
    provenance: tuple[Provenance, ...] = Field(min_length=1)


class VoyageEconomicsResult(StrictEconomicsModel):
    schema_version: Literal["1.0"] = "1.0"
    engine_version: Literal["voyage-economics-1.0.0"] = "voyage-economics-1.0.0"
    voyage_id: str
    voyage_reference: str
    calculated_at: datetime
    cost_semantic: Literal["IMPLIED_VOYAGE_ECONOMIC_COST"] = (
        "IMPLIED_VOYAGE_ECONOMIC_COST"
    )
    market_freight_rate: Literal[None] = None
    feasibility_status: FeasibilityStatus
    feasibility_warnings: tuple[str, ...]
    executable: bool
    timeline: VoyageTimeline
    fuel_breakdown: tuple[FuelCostLine, ...]
    cost_lines: tuple[VoyageCostLine, ...]
    known_cost_subtotal: Decimal
    total_voyage_cost: Decimal | None = Field(default=None, ge=0)
    implied_voyage_economic_cost_per_delivered_tonne: Decimal | None = Field(
        default=None, ge=0
    )
    delivered_tonnage_mt: Decimal = Field(gt=0)
    delivered_tonnage_basis: DeliveredTonnageBasis
    completeness_status: EconomicsCompletenessStatus
    missing_inputs: tuple[str, ...]
    assumptions: tuple[EconomicsAssumption, ...]
    quoted_market_freight: FreightMarketObservation | None = None
    provenance: Provenance
