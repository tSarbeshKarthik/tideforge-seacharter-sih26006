"""Validated port-reference and vessel/berth feasibility contracts.

Reference facts remain distinct from runtime vessel inputs.  The models in this
module intentionally preserve source wording alongside conservative
normalisations; unsupported facts stay ``None`` or produce ``UNKNOWN`` checks.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.entities import Vessel
from domain.enums import CommodityType, FeasibilityStatus
from domain.provenance import Provenance


class HandlingClassification(StrEnum):
    """Conservative normalisation of the PPA handling-description column."""

    MECHANISED = "MECHANISED"
    NON_MECHANISED = "NON_MECHANISED"
    PIPELINE = "PIPELINE"
    MOBILE_CRANE = "MOBILE_CRANE"
    UNKNOWN = "UNKNOWN"


class BerthConditionCode(StrEnum):
    """Source-derived conditions understood in the Phase B1 snapshot."""

    HIGH_TIDE_BERTHING = "HIGH_TIDE_BERTHING"
    HIGH_TIDE_SAILING = "HIGH_TIDE_SAILING"
    HIGH_TIDE_DRAFT_ALLOWANCE = "HIGH_TIDE_DRAFT_ALLOWANCE"
    OPERATIONAL_RESTRICTION = "OPERATIONAL_RESTRICTION"


class FeasibilityCheckName(StrEnum):
    """Deterministic checks emitted by the feasibility engine."""

    COMMODITY = "COMMODITY"
    LOA = "LOA"
    BEAM = "BEAM"
    DRAFT = "DRAFT"
    DESIGN_VESSEL_TONNAGE = "DESIGN_VESSEL_TONNAGE"
    OPERATIONAL_CONDITION = "OPERATIONAL_CONDITION"
    DWT_REFERENCE = "DWT_REFERENCE"
    TIDE = "TIDE"
    PILOTAGE = "PILOTAGE"
    ADJACENT_BERTH = "ADJACENT_BERTH"


class ReferenceSource(BaseModel):
    """Metadata for one acquired authoritative source artifact."""

    model_config = ConfigDict(frozen=True)

    source_title: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    document_title: str | None = None
    document_url: str | None = None
    source_updated_date: date | None = None
    retrieved_at: datetime
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    content_scope: str = Field(min_length=1)
    provenance: Provenance


class BerthCondition(BaseModel):
    """A condition preserved from an official berth-table remark.

    Draft activation fields are deliberately explicit.  ``activation_above``
    represents a conditional extension above the tabulated draft, while
    ``activation_at_or_above`` represents a condition attached to a stated
    boundary.  An always-applicable restriction requires operational review.
    """

    model_config = ConfigDict(frozen=True)

    code: BerthConditionCode
    source_text: str = Field(min_length=1)
    activation_above_draft_metres: float | None = Field(default=None, gt=0)
    activation_at_or_above_draft_metres: float | None = Field(default=None, gt=0)
    conditional_max_draft_metres: float | None = Field(default=None, gt=0)
    always_requires_confirmation: bool = False

    @model_validator(mode="after")
    def validate_activation(self) -> BerthCondition:
        if (
            self.activation_above_draft_metres is not None
            and self.activation_at_or_above_draft_metres is not None
        ):
            raise ValueError("A condition cannot have two draft activation modes.")
        return self


class BerthReference(BaseModel):
    """One source-aligned, normalized PPA berth/terminal record."""

    model_config = ConfigDict(frozen=True)

    berth_id: str = Field(pattern=r"^PPA-BERTH-\d{2}$")
    source_sequence: int = Field(gt=0)
    source_berth_name: str = Field(min_length=1)
    canonical_name: str = Field(min_length=1)
    source_commodity: str = Field(min_length=1)
    normalized_commodities: tuple[CommodityType, ...] = ()
    max_loa_metres: float | None = Field(default=None, gt=0)
    max_beam_metres: float | None = Field(default=None, gt=0)
    max_draft_metres: float | None = Field(default=None, gt=0)
    source_handling: str | None = None
    handling_classification: HandlingClassification
    source_remarks: str | None = None
    conditions: tuple[BerthCondition, ...] = ()
    provenance: Provenance


class PortReferenceSnapshot(BaseModel):
    """Last-known-valid deterministic Paradip reference snapshot."""

    model_config = ConfigDict(frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    reference_id: str = Field(min_length=1)
    port_name: Literal["Paradip Port Authority"] = "Paradip Port Authority"
    provider: str = Field(min_length=1)
    provider_version: str = Field(min_length=1)
    parser_version: str = Field(min_length=1)
    created_at: datetime
    record_count: int = Field(gt=0)
    source: ReferenceSource
    related_sources: tuple[ReferenceSource, ...] = ()
    berths: tuple[BerthReference, ...]

    @model_validator(mode="after")
    def validate_snapshot_integrity(self) -> PortReferenceSnapshot:
        if self.record_count != len(self.berths):
            raise ValueError("record_count must equal the number of berth records.")
        identifiers = [berth.berth_id for berth in self.berths]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Stable berth identifiers must be unique.")
        sequences = [berth.source_sequence for berth in self.berths]
        if len(sequences) != len(set(sequences)):
            raise ValueError("Source sequence values must be unique.")
        return self

    def berth(self, berth_id: str) -> BerthReference | None:
        """Return a berth by stable identifier without exposing storage paths."""
        return next((berth for berth in self.berths if berth.berth_id == berth_id), None)


class FeasibilityCheck(BaseModel):
    """One auditable constraint check."""

    model_config = ConfigDict(frozen=True)

    check: FeasibilityCheckName
    status: FeasibilityStatus
    reason_code: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    actual_value: float | str | None = None
    limit_value: float | str | None = None


class VesselBerthFeasibilityRequest(BaseModel):
    """Typed API/engine input for one vessel and one snapshot berth."""

    model_config = ConfigDict(extra="forbid")

    vessel: Vessel
    commodity: CommodityType
    berth_id: str = Field(pattern=r"^PPA-BERTH-\d{2}$")
    reference_id: str | None = None


class VesselBerthFeasibilityResult(BaseModel):
    """Deterministic, explained vessel-to-berth feasibility output."""

    model_config = ConfigDict(frozen=True)

    reference_id: str
    berth_id: str
    overall_status: FeasibilityStatus
    checks: tuple[FeasibilityCheck, ...]
    conditions: tuple[BerthCondition, ...]
    reasons: tuple[str, ...]
    source_provenance: Provenance
