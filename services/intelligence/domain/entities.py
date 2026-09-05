"""
TideForge Domain Models — Core Entities
SIH2026 · SIH26006 · Ministry of Steel

Port, Berth, Vessel, ProcurementRequirement.

Geographic, physical, and operational facts that are NOT synthetic
must have authoritative provenance before being used in decisions.

Unknown physical facts must be None — never substitute a fake value.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.enums import (
    CommodityType,
    RiskProfile,
    VesselSizeClass,
)
from domain.provenance import UNKNOWN_PROVENANCE, Provenance

# ── Annotated constraint aliases ──────────────────────────────────────────────

PositiveFloat = Annotated[float, Field(gt=0)]
NonNegativeFloat = Annotated[float, Field(ge=0)]
Probability = Annotated[float, Field(ge=0.0, le=1.0)]
LatitudeDegrees = Annotated[float, Field(ge=-90.0, le=90.0)]
LongitudeDegrees = Annotated[float, Field(ge=-180.0, le=180.0)]


# ── Port ──────────────────────────────────────────────────────────────────────

class Port(BaseModel):
    """
    A bulk cargo port.

    Physical dimensions and operational facts must be provenance-backed
    before use in feasibility computations. Unknown values MUST be None.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    un_locode: str = Field(
        description="UN/LOCODE 5-character port code.",
        pattern=r"^[A-Z]{2}[A-Z0-9]{3}$",
        examples=["INPAT", "INVTZ", "AUDBP"],
    )
    name: str = Field(description="Human-readable port name.", min_length=1)
    country_iso2: str = Field(
        description="ISO 3166-1 alpha-2 country code.",
        pattern=r"^[A-Z]{2}$",
    )
    latitude: LatitudeDegrees = Field(description="Port centroid latitude (WGS-84).")
    longitude: LongitudeDegrees = Field(description="Port centroid longitude (WGS-84).")

    # Physical facts — nullable because unknown is acceptable, fake is not
    max_draft_metres: float | None = Field(
        default=None,
        description="Maximum permissible vessel draft at MHWS (metres). None = unknown.",
        gt=0,
    )
    max_loa_metres: float | None = Field(
        default=None,
        description="Maximum vessel length overall (metres). None = unknown.",
        gt=0,
    )
    max_beam_metres: float | None = Field(
        default=None,
        description="Maximum vessel beam (metres). None = unknown.",
        gt=0,
    )
    max_dwt_tonnes: float | None = Field(
        default=None,
        description="Maximum vessel DWT accepted at this port. None = unknown.",
        gt=0,
    )

    provenance: Provenance = Field(
        default=UNKNOWN_PROVENANCE,
        description="Provenance of port physical/operational data.",
    )
    notes: str | None = None


class Berth(BaseModel):
    """
    A specific berth within a port.

    Physical dimensions must come from authoritative port authority data.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    port_id: UUID = Field(description="Foreign key to Port.id.")
    berth_code: str = Field(description="Port-internal berth identifier.", min_length=1)
    name: str = Field(description="Berth name or designation.", min_length=1)

    max_draft_metres: float | None = Field(default=None, gt=0)
    max_loa_metres: float | None = Field(default=None, gt=0)
    max_beam_metres: float | None = Field(default=None, gt=0)
    max_dwt_tonnes: float | None = Field(default=None, gt=0)

    # Loading/unloading rate in metric tonnes per day
    bulk_throughput_mt_per_day: float | None = Field(
        default=None,
        description="Bulk cargo throughput rate (MT/day). None = unknown.",
        gt=0,
    )

    provenance: Provenance = Field(default=UNKNOWN_PROVENANCE)
    notes: str | None = None


# ── Vessel ────────────────────────────────────────────────────────────────────

class Vessel(BaseModel):
    """
    A bulk carrier vessel.

    IMO number is the authoritative identifier.
    Physical characteristics come from ship registries — must be provenance-backed.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    imo_number: str | None = Field(
        default=None,
        description="IMO ship identification number (7 digits). None if unknown.",
        pattern=r"^\d{7}$",
    )
    name: str = Field(description="Vessel name.", min_length=1)
    size_class: VesselSizeClass = Field(description="Standardised bulk carrier size class.")

    # Physical dimensions — nullable (unknown is acceptable, fake is not)
    deadweight_tonnes: float | None = Field(
        default=None,
        description="Deadweight tonnage (DWT) in metric tonnes. None = unknown.",
        gt=0,
    )
    loa_metres: float | None = Field(
        default=None,
        description="Length overall (LOA) in metres. None = unknown.",
        gt=0,
    )
    beam_metres: float | None = Field(
        default=None,
        description="Beam (breadth) in metres. None = unknown.",
        gt=0,
    )
    draft_laden_metres: float | None = Field(
        default=None,
        description="Laden draft in metres. None = unknown.",
        gt=0,
    )

    # Performance — nullable
    speed_laden_knots: float | None = Field(
        default=None,
        description="Service speed laden (knots). None = unknown.",
        gt=0,
    )
    fuel_consumption_mt_per_day: float | None = Field(
        default=None,
        description="Main engine fuel consumption at sea (MT/day). None = unknown.",
        gt=0,
    )

    flag_iso2: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{2}$",
        description="ISO 3166-1 alpha-2 flag state code.",
    )

    provenance: Provenance = Field(default=UNKNOWN_PROVENANCE)
    notes: str | None = None

    @model_validator(mode="after")
    def reject_real_identity_for_synthetic_vessel(self) -> Vessel:
        """Keep synthetic reference vessels disjoint from real ship identities."""
        if self.provenance.is_synthetic and self.imo_number is not None:
            raise ValueError("Synthetic reference vessels must not receive an IMO number.")
        return self


# ── ProcurementRequirement ────────────────────────────────────────────────────

class ProcurementRequirement(BaseModel):
    """
    A cargo procurement requirement from a steel plant.

    This is the primary input to the TideForge decision pipeline.

    RULE: Tonnage must be positive.
    RULE: Dates must be logically ordered.
    RULE: Synthetic requirements must carry SYNTHETIC provenance.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    reference: str = Field(
        description="Human-readable reference code (e.g., 'PR-2026-001').",
        min_length=1,
    )
    commodity: CommodityType = Field(description="Commodity type required.")

    required_volume_mt: PositiveFloat = Field(
        description="Required cargo volume in metric tonnes.",
    )
    tolerance_pct: float = Field(
        default=0.05,
        description=(
            "Acceptable volume tolerance as a fraction (e.g., 0.05 = ±5%). "
            "Must be in [0, 0.20]."
        ),
        ge=0.0,
        le=0.20,
    )

    # Planning window
    requirement_date: date = Field(
        description="Date the requirement was recorded.",
    )
    laycan_start: date = Field(
        description="Earliest acceptable vessel laydays commencement date.",
    )
    laycan_end: date = Field(
        description="Latest acceptable vessel laydays commencement date.",
    )
    required_delivery_by: date = Field(
        description="Cargo must be discharged by this date.",
    )

    origin_port_id: UUID | None = Field(
        default=None,
        description="Loading port UUID (Port.id). None if not yet decided.",
    )
    destination_port_id: UUID | None = Field(
        default=None,
        description="Discharge port UUID (Port.id). None if not yet decided.",
    )

    risk_profile: RiskProfile = Field(
        default=RiskProfile.BALANCED,
        description="Operator's stated risk preference for this procurement.",
    )

    # Economics — nullable until market data is available
    budget_ceiling_usd_per_mt: float | None = Field(
        default=None,
        description="Maximum acceptable all-in freight cost (USD/MT). None = not set.",
        gt=0,
    )

    provenance: Provenance = Field(default=UNKNOWN_PROVENANCE)
    notes: str | None = None

    @model_validator(mode="after")
    def validate_date_ordering(self) -> ProcurementRequirement:
        """Laycan window and delivery date must be logically ordered."""
        if self.laycan_start < self.requirement_date:
            raise ValueError(
                f"laycan_start ({self.laycan_start}) must be >= "
                f"requirement_date ({self.requirement_date})."
            )
        if self.laycan_end < self.laycan_start:
            raise ValueError(
                f"laycan_end ({self.laycan_end}) must be >= laycan_start ({self.laycan_start})."
            )
        if self.required_delivery_by < self.laycan_end:
            raise ValueError(
                f"required_delivery_by ({self.required_delivery_by}) must be >= "
                f"laycan_end ({self.laycan_end})."
            )
        return self
