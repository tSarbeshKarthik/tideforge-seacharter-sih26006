"""Contracts for deterministic, explicitly synthetic reference-case execution."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.entities import Vessel
from domain.enums import CommodityType, FeasibilityStatus, ProvenanceQuality
from domain.maritime_routes import MaritimeRouteResult
from domain.port_reference import VesselBerthFeasibilityResult
from domain.provenance import Provenance
from domain.terminal_reference import DbctVesselCompatibilityResult
from domain.voyage_economics import (
    BunkerPrice,
    CostSectionInput,
    EconomicsAssumption,
    ExplicitDuration,
    FuelConsumptionProfile,
    HandlingRate,
    TimeCharterHireInput,
    VesselSpeed,
    VoyageEconomicsResult,
)

TF_RC01_BANNER = (
    "Prototype scenario result — not an observed SAIL voyage, market freight rate, "
    "charter quote, or Baltic assessment."
)


class StrictReferenceCaseModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class ScenarioInputClass(StrEnum):
    AUTHORITATIVE_OBSERVED = "AUTHORITATIVE_OBSERVED"
    SCENARIO_ASSUMPTION = "SCENARIO_ASSUMPTION"
    UNKNOWN = "UNKNOWN"


class ScenarioInputRecord(StrictReferenceCaseModel):
    input_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    label: str = Field(min_length=1)
    classification: ScenarioInputClass
    value_description: str | None = None
    provenance: Provenance
    notes: str | None = None

    @model_validator(mode="after")
    def keep_classification_and_provenance_aligned(self) -> ScenarioInputRecord:
        if self.classification == ScenarioInputClass.SCENARIO_ASSUMPTION:
            if not self.provenance.is_synthetic:
                raise ValueError("SCENARIO_ASSUMPTION records require synthetic provenance.")
            if self.value_description is None:
                raise ValueError("A scenario assumption must disclose its supplied value.")
        elif self.classification == ScenarioInputClass.AUTHORITATIVE_OBSERVED:
            if self.provenance.is_synthetic or not self.provenance.is_decision_safe:
                raise ValueError(
                    "AUTHORITATIVE_OBSERVED records require established non-synthetic "
                    "provenance."
                )
            if self.value_description is None:
                raise ValueError("An authoritative/observed record must disclose its value.")
        else:
            if self.provenance.quality_class != ProvenanceQuality.UNKNOWN:
                raise ValueError("UNKNOWN records require UNKNOWN provenance.")
            if self.value_description is not None:
                raise ValueError("UNKNOWN records must leave value_description unresolved.")
        return self


class TfRc01ScenarioInput(StrictReferenceCaseModel):
    schema_version: Literal["1.0"] = "1.0"
    scenario_id: Literal["TF-RC01-BASE"] = "TF-RC01-BASE"
    scenario_version: Literal["1.0"] = "1.0"
    title: Literal["TF-RC01 — Prototype Reference Voyage"] = (
        "TF-RC01 — Prototype Reference Voyage"
    )
    banner: str = Field(default=TF_RC01_BANNER, min_length=1)
    calculation_as_of: datetime
    route_artifact: str = Field(min_length=1)
    origin_berth_id: Literal["DBCT-BERTH-1"] = "DBCT-BERTH-1"
    destination_berth_id: Literal["PPA-BERTH-03"] = "PPA-BERTH-03"
    vessel: Vessel
    commodity: Literal[CommodityType.COKING_COAL] = CommodityType.COKING_COAL
    parcel_tonnage_mt: Decimal = Field(gt=0)
    laden_speed: VesselSpeed
    loading_rate: HandlingRate
    discharge_rate: HandlingRate
    loading_wait: ExplicitDuration
    discharge_wait: ExplicitDuration
    other_port_wait: ExplicitDuration
    fuel_consumption: FuelConsumptionProfile
    bunker_prices: tuple[BunkerPrice, ...] = Field(min_length=1)
    time_charter_hire: TimeCharterHireInput
    cost_sections: tuple[CostSectionInput, ...] = Field(min_length=1)
    economic_assumptions: tuple[EconomicsAssumption, ...] = Field(min_length=1)
    classified_inputs: tuple[ScenarioInputRecord, ...] = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def enforce_prototype_boundary(self) -> TfRc01ScenarioInput:
        if self.banner != TF_RC01_BANNER:
            raise ValueError("The permanent TF-RC01 prototype banner cannot be changed.")
        if not self.provenance.is_synthetic or not self.vessel.provenance.is_synthetic:
            raise ValueError("TF-RC01 input and reference vessel must remain synthetic.")
        if self.vessel.imo_number is not None:
            raise ValueError("The synthetic TF-RC01 vessel must not carry an IMO number.")
        if any(
            assumption.classification.value != "SCENARIO_ASSUMPTION"
            or not assumption.provenance.is_synthetic
            for assumption in self.economic_assumptions
        ):
            raise ValueError(
                "Every TF-RC01 non-route economic input must remain a synthetic "
                "SCENARIO_ASSUMPTION."
            )
        record_ids = [record.input_id for record in self.classified_inputs]
        if len(record_ids) != len(set(record_ids)):
            raise ValueError("Scenario classification record identifiers must be unique.")
        classifications = {record.classification for record in self.classified_inputs}
        if not all(item in classifications for item in ScenarioInputClass):
            raise ValueError("TF-RC01 must disclose authoritative, scenario, and unknown inputs.")
        return self


class FeasibilityGate(StrictReferenceCaseModel):
    aggregate_status: FeasibilityStatus
    permits_analytical_economics: bool
    operationally_cleared: Literal[False] = False
    evaluation_order: Literal[
        "ORIGIN_AND_DESTINATION_FEASIBILITY_BEFORE_VOYAGE_ECONOMICS"
    ] = "ORIGIN_AND_DESTINATION_FEASIBILITY_BEFORE_VOYAGE_ECONOMICS"
    notes: tuple[str, ...]


class SyntheticContentSummary(StrictReferenceCaseModel):
    denominator: Literal["classified_input_records"] = "classified_input_records"
    classified_record_count: int = Field(gt=0)
    synthetic_record_count: int = Field(ge=0)
    synthetic_record_percentage: Decimal = Field(ge=0, le=100)
    contains_synthetic_data: Literal[True] = True
    decision_safe: Literal[False] = False


class ReferenceScenarioStatus(StrEnum):
    CALCULATED_WITH_FEASIBILITY_CAVEATS = "CALCULATED_WITH_FEASIBILITY_CAVEATS"
    BLOCKED_BY_FEASIBILITY = "BLOCKED_BY_FEASIBILITY"


class TfRc01ReferenceCaseResult(StrictReferenceCaseModel):
    schema_version: Literal["1.0"] = "1.0"
    scenario_id: Literal["TF-RC01-BASE"] = "TF-RC01-BASE"
    scenario_version: Literal["1.0"] = "1.0"
    title: Literal["TF-RC01 — Prototype Reference Voyage"] = (
        "TF-RC01 — Prototype Reference Voyage"
    )
    banner: str = Field(default=TF_RC01_BANNER, min_length=1)
    status: ReferenceScenarioStatus
    analytical_economics_completed: bool
    operationally_executable: Literal[False] = False
    route_artifact: str
    route: MaritimeRouteResult
    vessel: Vessel
    origin_feasibility: DbctVesselCompatibilityResult
    destination_feasibility: VesselBerthFeasibilityResult
    feasibility_gate: FeasibilityGate
    economics_result: VoyageEconomicsResult | None
    classified_inputs: tuple[ScenarioInputRecord, ...] = Field(min_length=1)
    synthetic_content: SyntheticContentSummary
    generated_at: datetime
    engine_version: Literal["tf-rc01-reference-case-1.0.0"] = (
        "tf-rc01-reference-case-1.0.0"
    )
    provenance: Provenance

    @model_validator(mode="after")
    def enforce_result_boundary(self) -> TfRc01ReferenceCaseResult:
        if self.banner != TF_RC01_BANNER:
            raise ValueError("The permanent TF-RC01 prototype banner cannot be changed.")
        rejected = self.feasibility_gate.aggregate_status == FeasibilityStatus.REJECTED
        if self.feasibility_gate.permits_analytical_economics == rejected:
            raise ValueError("Feasibility-gate permission must be false exactly when rejected.")
        if rejected:
            if self.economics_result is not None or self.analytical_economics_completed:
                raise ValueError("A rejected feasibility gate must not produce economics.")
            if self.status != ReferenceScenarioStatus.BLOCKED_BY_FEASIBILITY:
                raise ValueError("A rejected feasibility gate must report blocked status.")
        else:
            if self.status != ReferenceScenarioStatus.CALCULATED_WITH_FEASIBILITY_CAVEATS:
                raise ValueError("A permitted analytical result must retain caveat status.")
            if self.economics_result is None or not self.analytical_economics_completed:
                raise ValueError("A permitted analytical run must retain its economics result.")
            if (
                self.economics_result.feasibility_status
                != self.feasibility_gate.aggregate_status
            ):
                raise ValueError("Economics must preserve the feasibility-gate status.")
            if self.economics_result.executable:
                raise ValueError(
                    "Synthetic TF-RC01 economics must not be operationally executable."
                )
            if self.economics_result.market_freight_rate is not None:
                raise ValueError("TF-RC01 does not contain a market freight rate.")
            if self.economics_result.quoted_market_freight is not None:
                raise ValueError("TF-RC01 does not contain a charter quote or market observation.")
        total_records = len(self.classified_inputs)
        synthetic_records = sum(
            record.provenance.is_synthetic for record in self.classified_inputs
        )
        expected_percentage = Decimal(synthetic_records) * Decimal(100) / Decimal(
            total_records
        )
        if (
            self.synthetic_content.classified_record_count != total_records
            or self.synthetic_content.synthetic_record_count != synthetic_records
            or self.synthetic_content.synthetic_record_percentage != expected_percentage
        ):
            raise ValueError("Synthetic-content summary must match classified input records.")
        return self
