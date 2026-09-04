"""Generic layered contracts for authoritative port and berth references."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.entities import Vessel
from domain.enums import CommodityType, FeasibilityStatus, VesselSizeClass
from domain.port_reference import FeasibilityCheck, HandlingClassification, ReferenceSource
from domain.provenance import Provenance
from domain.terminal_reference import GeographicReferencePoint


class PortSourceLayer(StrEnum):
    """Priority-bearing source layers retained without overwriting history."""

    STATIC_BERTH_REFERENCE = "STATIC_BERTH_REFERENCE"
    CURRENT_OPERATIONAL_RESTRICTION = "CURRENT_OPERATIONAL_RESTRICTION"
    OPERATIONAL_CARGO_EVIDENCE = "OPERATIONAL_CARGO_EVIDENCE"
    PORT_IDENTITY_REFERENCE = "PORT_IDENTITY_REFERENCE"


class OperationalConditionType(StrEnum):
    """Reusable classes of source-derived operational conditions."""

    TIDE_REQUIREMENT = "TIDE_REQUIREMENT"
    TWO_PILOTS = "TWO_PILOTS"
    NIGHT_TWO_PILOTS = "NIGHT_TWO_PILOTS"
    ADJACENT_BERTH_CLEARANCE = "ADJACENT_BERTH_CLEARANCE"
    ADJACENT_CAPESIZE_LOA = "ADJACENT_CAPESIZE_LOA"
    CASE_BY_CASE_HIGHER_DRAFT = "CASE_BY_CASE_HIGHER_DRAFT"


class MovementPeriod(StrEnum):
    """Context supplied by a caller; never inferred from wall-clock time."""

    DAY = "DAY"
    NIGHT = "NIGHT"


class AuthoritativePortIdentityReference(BaseModel):
    """Generic authoritative identity for an Indian or overseas port."""

    model_config = ConfigDict(frozen=True)

    port_id: str = Field(min_length=1)
    canonical_name: str = Field(min_length=1)
    authority_name: str = Field(min_length=1)
    region: str = Field(min_length=1)
    country_iso2: str = Field(pattern=r"^[A-Z]{2}$")
    reference_point: GeographicReferencePoint | None = None
    provenance: Provenance


class BerthLimitReference(BaseModel):
    """Physical values from one source layer; unknown values remain null."""

    model_config = ConfigDict(frozen=True)

    max_loa_metres: float | None = Field(default=None, gt=0)
    max_beam_metres: float | None = Field(default=None, gt=0)
    max_draft_metres: float | None = Field(default=None, gt=0)
    reference_dwt_tonnes: float | None = Field(default=None, gt=0)
    is_hard_max_dwt: bool = False
    tide_requirement_metres: float | None = Field(default=None, ge=0)
    source_loa_text: str | None = None
    source_beam_text: str | None = None
    source_draft_text: str | None = None
    source_dwt_text: str | None = None


class AuthoritativeBerthReference(BaseModel):
    """One stable source berth entry from a port's static reference layer."""

    model_config = ConfigDict(frozen=True)

    berth_id: str = Field(min_length=1)
    source_sequence: int = Field(gt=0)
    source_berth_name: str = Field(min_length=1)
    canonical_name: str = Field(min_length=1)
    harbour_group: str = Field(min_length=1)
    source_cargo: str = Field(min_length=1)
    normalized_commodities: tuple[CommodityType, ...] = ()
    source_equipment: str | None = None
    handling_classification: HandlingClassification
    static_limits: BerthLimitReference
    source_remarks: str | None = None
    provenance: Provenance


class OperationalCondition(BaseModel):
    """A current restriction whose procedural and contextual meaning is retained."""

    model_config = ConfigDict(frozen=True)

    condition_id: str = Field(min_length=1)
    condition_type: OperationalConditionType
    source_text: str = Field(min_length=1)
    adjacent_berth_code: str | None = None
    minimum_clearance_metres: float | None = Field(default=None, gt=0)
    capesize_adjacent_max_loa_metres: float | None = Field(default=None, gt=0)
    loa_trigger_above_metres: float | None = Field(default=None, gt=0)
    beam_trigger_above_metres: float | None = Field(default=None, gt=0)
    dwt_trigger_above_tonnes: float | None = Field(default=None, gt=0)
    movement_period: MovementPeriod | None = None
    always_requires_authority_confirmation: bool = True
    provenance: Provenance


class OperationalRestrictionOverlay(BaseModel):
    """Current operational values that take precedence over overlapping static facts."""

    model_config = ConfigDict(frozen=True)

    overlay_id: str = Field(min_length=1)
    berth_id: str = Field(min_length=1)
    source_berth_name: str = Field(min_length=1)
    source_layer: PortSourceLayer = PortSourceLayer.CURRENT_OPERATIONAL_RESTRICTION
    current_limits: BerthLimitReference
    conditions: tuple[OperationalCondition, ...] = ()
    provenance: Provenance


class PortCargoEvidence(BaseModel):
    """Official operational evidence supporting a narrow cargo normalization."""

    model_config = ConfigDict(frozen=True)

    evidence_id: str = Field(min_length=1)
    berth_id: str = Field(min_length=1)
    source_cargo_term: str = Field(min_length=1)
    normalized_commodity: CommodityType
    source_context: str = Field(min_length=1)
    source_layer: PortSourceLayer = PortSourceLayer.OPERATIONAL_CARGO_EVIDENCE
    provenance: Provenance


class AuthoritativePortSnapshot(BaseModel):
    """Last-known-valid multi-layer berth snapshot for any supported port."""

    model_config = ConfigDict(frozen=True)

    schema_version: Literal["2.0"] = "2.0"
    reference_id: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    provider_version: str = Field(min_length=1)
    parser_version: str = Field(min_length=1)
    created_at: datetime
    record_count: int = Field(gt=0)
    port: AuthoritativePortIdentityReference
    static_source: ReferenceSource
    related_sources: tuple[ReferenceSource, ...]
    berths: tuple[AuthoritativeBerthReference, ...]
    operational_overlays: tuple[OperationalRestrictionOverlay, ...] = ()
    cargo_evidence: tuple[PortCargoEvidence, ...] = ()

    @model_validator(mode="after")
    def validate_integrity(self) -> AuthoritativePortSnapshot:
        if self.record_count != len(self.berths):
            raise ValueError("record_count must equal the number of berth records.")
        berth_ids = [berth.berth_id for berth in self.berths]
        if len(berth_ids) != len(set(berth_ids)):
            raise ValueError("Authoritative berth identifiers must be unique.")
        sequences = [berth.source_sequence for berth in self.berths]
        if len(sequences) != len(set(sequences)):
            raise ValueError("Authoritative source sequences must be unique.")
        known_berths = set(berth_ids)
        overlay_berths = [overlay.berth_id for overlay in self.operational_overlays]
        if len(overlay_berths) != len(set(overlay_berths)):
            raise ValueError("Only one current operational overlay is allowed per berth.")
        if any(berth_id not in known_berths for berth_id in overlay_berths):
            raise ValueError("Operational overlays must reference known berths.")
        if any(item.berth_id not in known_berths for item in self.cargo_evidence):
            raise ValueError("Cargo evidence must reference known berths.")
        return self

    def berth(self, berth_id: str) -> AuthoritativeBerthReference | None:
        return next((berth for berth in self.berths if berth.berth_id == berth_id), None)

    def overlay(self, berth_id: str) -> OperationalRestrictionOverlay | None:
        return next(
            (item for item in self.operational_overlays if item.berth_id == berth_id),
            None,
        )


class AdjacentBerthContext(BaseModel):
    """Caller-supplied state for evaluating a published adjacent-berth dependency."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    berth_code: str = Field(min_length=1)
    occupied: bool
    vessel_loa_metres: float | None = Field(default=None, gt=0)
    vessel_size_class: VesselSizeClass | None = None
    clearance_metres: float | None = Field(default=None, ge=0)


class BerthOperationalContext(BaseModel):
    """Dynamic facts supplied by a caller; absent values remain unknown."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    movement_period: MovementPeriod | None = None
    tide_requirement_confirmed: bool | None = None
    two_pilots_confirmed: bool | None = None
    adjacent_berths: tuple[AdjacentBerthContext, ...] = ()


class AuthoritativePortBerthFeasibilityRequest(BaseModel):
    """Generic vessel/berth request suitable for future port providers."""

    model_config = ConfigDict(extra="forbid")

    port_id: str = Field(min_length=1)
    berth_id: str = Field(min_length=1)
    vessel: Vessel
    commodity: CommodityType
    operational_context: BerthOperationalContext = Field(default_factory=BerthOperationalContext)
    reference_id: str | None = None


class AppliedConstraintSource(BaseModel):
    """The source layer selected for one evaluated physical field."""

    model_config = ConfigDict(frozen=True)

    field: str = Field(min_length=1)
    value: float
    source_layer: PortSourceLayer
    source_title: str = Field(min_length=1)


class AuthoritativePortBerthFeasibilityResult(BaseModel):
    """Auditable conservative result for a generic authoritative port snapshot."""

    model_config = ConfigDict(frozen=True)

    reference_id: str
    port_id: str
    berth_id: str
    overall_status: FeasibilityStatus
    checks: tuple[FeasibilityCheck, ...]
    conditions: tuple[OperationalCondition, ...]
    applied_constraints: tuple[AppliedConstraintSource, ...]
    reasons: tuple[str, ...]
    source_provenance: Provenance
