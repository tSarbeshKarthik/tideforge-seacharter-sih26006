"""Port/terminal hierarchy and DBCT-specific authoritative reference contracts."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.entities import Vessel
from domain.enums import CommodityType, FeasibilityStatus
from domain.port_reference import FeasibilityCheck, ReferenceSource
from domain.provenance import Provenance


class ReferencePointSemantic(StrEnum):
    """Non-navigational meanings allowed for a stored reference coordinate."""

    PORT_REFERENCE_POINT = "PORT_REFERENCE_POINT"
    TERMINAL_REFERENCE_POINT = "TERMINAL_REFERENCE_POINT"
    PILOT_BOARDING_REFERENCE = "PILOT_BOARDING_REFERENCE"
    PORT_LEVEL_MARITIME_REFERENCE = "PORT_LEVEL_MARITIME_REFERENCE"


class DepthSemantic(StrEnum):
    """Exact physical meaning of an official depth value."""

    BERTH_DESIGN_DEPTH = "BERTH_DESIGN_DEPTH"
    CHANNEL_DEPTH_AT_BERTH = "CHANNEL_DEPTH_AT_BERTH"
    NON_CHANNEL_MANOEUVRING_DEPTH = "NON_CHANNEL_MANOEUVRING_DEPTH"


class TonnageConstraintSemantic(StrEnum):
    """Semantics for source vessel-tonnage references."""

    DESIGN_VESSEL_MAXIMUM = "DESIGN_VESSEL_MAXIMUM"


class LoadingRateSemantic(StrEnum):
    """Semantics for published shiploader equipment rates."""

    PUBLISHED_EQUIPMENT_LOADING_RATE = "PUBLISHED_EQUIPMENT_LOADING_RATE"


class GeographicReferencePoint(BaseModel):
    """Economic/model reference point that is explicitly not navigational."""

    model_config = ConfigDict(frozen=True)

    semantic: ReferencePointSemantic
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    source_description: str = Field(min_length=1)
    provenance: Provenance


class PortIdentityReference(BaseModel):
    """An authoritative port identity, distinct from its terminals."""

    model_config = ConfigDict(frozen=True)

    port_id: Literal["PORT-HAY-POINT"] = "PORT-HAY-POINT"
    canonical_name: Literal["Port of Hay Point"] = "Port of Hay Point"
    region: Literal["Queensland"] = "Queensland"
    country_iso2: Literal["AU"] = "AU"
    reference_point: GeographicReferencePoint | None = None
    provenance: Provenance


class TerminalIdentityReference(BaseModel):
    """An authoritative terminal identity nested within a port."""

    model_config = ConfigDict(frozen=True)

    terminal_id: Literal["DBCT"] = "DBCT"
    port_id: Literal["PORT-HAY-POINT"] = "PORT-HAY-POINT"
    canonical_name: Literal["Dalrymple Bay Coal Terminal"] = "Dalrymple Bay Coal Terminal"
    source_commodity_terms: tuple[str, ...]
    normalized_commodities: tuple[CommodityType, ...]
    provenance: Provenance


class DbctBerthReference(BaseModel):
    """One DBCT berth with design depth—not admissible vessel draft."""

    model_config = ConfigDict(frozen=True)

    berth_id: str = Field(pattern=r"^DBCT-BERTH-[1-4]$")
    source_berth_name: str = Field(pattern=r"^Berth [1-4]$")
    canonical_name: str = Field(min_length=1)
    berth_design_depth_metres: float = Field(gt=0)
    depth_datum: Literal["LAT"] = "LAT"
    depth_semantic: Literal[DepthSemantic.BERTH_DESIGN_DEPTH] = DepthSemantic.BERTH_DESIGN_DEPTH
    max_admissible_vessel_draft_metres: None = None
    source_remarks: str | None = None
    provenance: Provenance


class SharedDepthReference(BaseModel):
    """A depth reference shared by explicitly listed DBCT berths."""

    model_config = ConfigDict(frozen=True)

    depth_id: str = Field(min_length=1)
    semantic: DepthSemantic
    source_label: str = Field(min_length=1)
    metres: float = Field(gt=0)
    datum: Literal["LAT"] = "LAT"
    source_minimum_qualifier: bool
    applicable_berth_ids: tuple[str, ...]
    is_vessel_draft_limit: Literal[False] = False
    provenance: Provenance


class DesignVesselReference(BaseModel):
    """Source design-vessel value without promotion to a legal DWT limit."""

    model_config = ConfigDict(frozen=True)

    semantic: Literal[TonnageConstraintSemantic.DESIGN_VESSEL_MAXIMUM] = (
        TonnageConstraintSemantic.DESIGN_VESSEL_MAXIMUM
    )
    source_label: Literal["Design Vessel Maximum"] = "Design Vessel Maximum"
    tonnes: float = Field(gt=0)
    tonnage_basis: Literal["UNSPECIFIED_TONNES"] = "UNSPECIFIED_TONNES"
    applicable_berth_ids: tuple[str, ...]
    is_absolute_legal_dwt_limit: Literal[False] = False
    provenance: Provenance


class ShiploaderReference(BaseModel):
    """Published equipment rate, never expected or guaranteed productivity."""

    model_config = ConfigDict(frozen=True)

    shiploader_id: str = Field(pattern=r"^DBCT-SHIPLOADER-[1-3]$")
    source_name: str = Field(pattern=r"^Shiploader [1-3]$")
    loading_rate_tonnes_per_hour: float = Field(gt=0)
    rate_semantic: Literal[LoadingRateSemantic.PUBLISHED_EQUIPMENT_LOADING_RATE] = (
        LoadingRateSemantic.PUBLISHED_EQUIPMENT_LOADING_RATE
    )
    applicable_berth_ids: tuple[str, ...] = ()
    is_guaranteed_rate: Literal[False] = False
    is_expected_productivity: Literal[False] = False
    provenance: Provenance


class DbctTerminalReferenceSnapshot(BaseModel):
    """Last-known-valid DBCT terminal snapshot within Port of Hay Point."""

    model_config = ConfigDict(frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    reference_id: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    provider_version: str = Field(min_length=1)
    parser_version: str = Field(min_length=1)
    created_at: datetime
    record_count: int = Field(gt=0)
    port: PortIdentityReference
    terminal: TerminalIdentityReference
    source: ReferenceSource
    related_sources: tuple[ReferenceSource, ...]
    berths: tuple[DbctBerthReference, ...]
    shared_depth_references: tuple[SharedDepthReference, ...]
    design_vessel_reference: DesignVesselReference
    shiploaders: tuple[ShiploaderReference, ...]

    @model_validator(mode="after")
    def validate_integrity(self) -> DbctTerminalReferenceSnapshot:
        if self.record_count != len(self.berths):
            raise ValueError("record_count must equal the number of DBCT berth records.")
        berth_ids = [berth.berth_id for berth in self.berths]
        if len(berth_ids) != len(set(berth_ids)):
            raise ValueError("DBCT berth identifiers must be unique.")
        if self.terminal.port_id != self.port.port_id:
            raise ValueError("DBCT terminal must reference its containing port.")
        known_berths = set(berth_ids)
        applicable_sets = [
            set(reference.applicable_berth_ids) for reference in self.shared_depth_references
        ] + [set(self.design_vessel_reference.applicable_berth_ids)]
        if any(
            not identifiers or not identifiers.issubset(known_berths)
            for identifiers in applicable_sets
        ):
            raise ValueError("Constraint applicability must reference known DBCT berths.")
        loader_ids = [loader.shiploader_id for loader in self.shiploaders]
        if len(loader_ids) != len(set(loader_ids)):
            raise ValueError("DBCT shiploader identifiers must be unique.")
        if any(
            not set(loader.applicable_berth_ids).issubset(known_berths)
            for loader in self.shiploaders
        ):
            raise ValueError("Shiploader applicability must reference known DBCT berths.")
        return self

    def berth(self, berth_id: str) -> DbctBerthReference | None:
        return next((berth for berth in self.berths if berth.berth_id == berth_id), None)


class DbctCompatibilityCondition(BaseModel):
    """A structured reason terminal confirmation remains necessary."""

    model_config = ConfigDict(frozen=True)

    code: str = Field(min_length=1)
    description: str = Field(min_length=1)
    source_semantic: str = Field(min_length=1)


class DbctVesselCompatibilityRequest(BaseModel):
    """Typed request for one vessel, commodity, and DBCT berth."""

    model_config = ConfigDict(extra="forbid")

    vessel: Vessel
    commodity: CommodityType
    berth_id: str = Field(pattern=r"^DBCT-BERTH-[1-4]$")
    reference_id: str | None = None


class DbctVesselCompatibilityResult(BaseModel):
    """Conservative terminal/vessel compatibility result."""

    model_config = ConfigDict(frozen=True)

    reference_id: str
    port_id: str
    terminal_id: str
    berth_id: str
    overall_status: FeasibilityStatus
    checks: tuple[FeasibilityCheck, ...]
    conditions: tuple[DbctCompatibilityCondition, ...]
    reasons: tuple[str, ...]
    source_provenance: Provenance
