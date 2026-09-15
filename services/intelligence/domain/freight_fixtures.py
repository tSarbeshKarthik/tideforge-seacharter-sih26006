"""Commercial fixture evidence. A number labelled PI or voyage cost is never a target."""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool, StrictInt, field_validator, model_validator

from domain.cost_scope import CommercialCostScope
from domain.enums import CommodityType, ContractStructure, ProvenanceQuality
from domain.external_planning import (
    ExecutionMode,
    PlanningModel,
    PlanningReason,
    PlanningVesselClass,
)

RATE_BASIS = "VOYAGE_FREIGHT_USD_PER_MT_V1"


class CommercialRateBasis(PlanningModel):
    contract_type: ContractStructure
    rate_basis_id: str = Field(min_length=1)
    rate_status: Literal["CONCLUDED_FIXTURE", "INDICATIVE_QUOTE"]
    gross_or_net: Literal["GROSS", "NET", "UNKNOWN"]
    commission_status: Literal["INCLUDED", "EXCLUDED", "UNKNOWN"]
    cost_scope: CommercialCostScope

    def comparison_key(self) -> tuple[object, ...]:
        return (
            self.contract_type,
            self.rate_basis_id,
            self.rate_status,
            self.gross_or_net,
            self.commission_status,
            self.cost_scope.comparison_key(),
        )


class FixtureSource(PlanningModel):
    source_id: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    raw_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    evidence_locator: str = Field(min_length=1)


class HistoricalFreightFixture(CommercialRateBasis):
    schema_version: Literal["1.0"]
    fixture_id: str = Field(min_length=1)
    source_record_id: str = Field(min_length=1)
    revision_id: StrictInt = Field(ge=0)
    fixture_date: date
    label_available_at: AwareDatetime
    ingested_at: AwareDatetime
    timestamp_precision: Literal["DATE", "SECOND"]
    origin_location_id: str = Field(min_length=1)
    destination_location_id: str = Field(min_length=1)
    route_definition_version: str = Field(min_length=1)
    vessel_class: PlanningVesselClass
    commodity: CommodityType
    cargo_quantity_mt: float = Field(gt=0)
    quantity_basis: Literal["WET_METRIC_TONNE", "DRY_METRIC_TONNE"]
    laycan_start: date
    laycan_end: date
    target_measure: Literal["FIXTURE_RATE"]
    target_unit: Literal["USD_PER_MT"]
    freight_rate_usd_per_mt: float = Field(gt=0)
    source_id: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    raw_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    provenance_quality: ProvenanceQuality
    evidence_locator: str = Field(min_length=1)
    rights_id: str = Field(min_length=1)
    allowed_uses: tuple[Literal["TRAINING", "RESEARCH", "OPERATIONAL_INFERENCE", "DISPLAY"], ...]
    rights_valid_from: AwareDatetime
    rights_valid_to: AwareDatetime
    redistribution_policy: Literal["PROHIBITED", "INTERNAL_ONLY", "PERMITTED_WITH_ATTRIBUTION"]
    is_synthetic: StrictBool
    quality_flags: tuple[str, ...]

    @field_validator("cargo_quantity_mt", "freight_rate_usd_per_mt", mode="before")
    @classmethod
    def numeric_not_boolean(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("Boolean values are not measurements.")
        return value

    @model_validator(mode="after")
    def chronology(self) -> "HistoricalFreightFixture":
        if self.laycan_start > self.laycan_end:
            raise ValueError(PlanningReason.REVERSED_LAYCAN.value)
        if (
            self.fixture_date > self.label_available_at.date()
            or self.label_available_at > self.ingested_at
            or self.rights_valid_from >= self.rights_valid_to
        ):
            raise ValueError(PlanningReason.INVALID_DATE.value)
        if self.origin_location_id == self.destination_location_id:
            raise ValueError(PlanningReason.ROUTE_IDENTITY_UNRESOLVED.value)
        if self.is_synthetic != (self.provenance_quality == ProvenanceQuality.SYNTHETIC):
            raise ValueError("Synthetic classification and provenance must agree.")
        return self


class ComparabilityResult(PlanningModel):
    comparable: bool
    reasons: tuple[PlanningReason, ...]


class FixtureRejection(PlanningModel):
    record_sha256: str
    raw_record_json: str
    reasons: tuple[PlanningReason, ...]
    field_errors: tuple[str, ...] = ()


class IneligibleFixture(PlanningModel):
    fixture: HistoricalFreightFixture
    reasons: tuple[PlanningReason, ...]


class FixtureIngestionResult(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    mode: ExecutionMode
    source: FixtureSource
    source_checksum: str
    checksum_basis: Literal["CSV_BYTES", "CANONICAL_NORMALIZED_ROWS"]
    as_of: AwareDatetime
    accepted_raw_fixtures: tuple[HistoricalFreightFixture, ...]
    rejected_fixtures: tuple[FixtureRejection, ...]
    training_eligible_fixtures: tuple[HistoricalFreightFixture, ...]
    training_ineligible_fixtures: tuple[IneligibleFixture, ...]
    submitted_count: int
    accepted_count: int
    rejected_count: int
    eligible_count: int
    ineligible_count: int
