"""
TideForge Domain Models — Provenance
SIH2026 · SIH26006 · Ministry of Steel

Provenance tracking for all data entering TideForge.

RULE: Synthetic data must never masquerade as authoritative.
RULE: UNKNOWN provenance must never drive decisions.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.enums import ProvenanceQuality


class Provenance(BaseModel):
    """
    Data provenance record.

    Every data point that informs a decision must carry provenance.
    When provenance is unknown, use quality_class=UNKNOWN and leave
    source fields as None — do NOT fabricate a source.

    Synthetic data MUST set is_synthetic=True.
    Synthetic data with quality_class != SYNTHETIC is a validation error.
    """

    model_config = ConfigDict(frozen=True)

    source_name: str | None = Field(
        default=None,
        description="Human-readable name of the data source.",
        examples=["Visakhapatnam Port Authority", "Baltic Exchange"],
    )
    source_url: str | None = Field(
        default=None,
        description="URL of the original source document or dataset.",
    )
    publisher: str | None = Field(
        default=None,
        description="Organization that published the data.",
        examples=["Ministry of Steel, Government of India"],
    )
    retrieved_at: datetime | None = Field(
        default=None,
        description="UTC datetime when this data was retrieved or ingested.",
    )
    effective_date: date | None = Field(
        default=None,
        description="The date the data is valid as of (may differ from retrieval date).",
    )
    license_class: str | None = Field(
        default=None,
        description="License governing use of this data (e.g., 'CC-BY-4.0', 'Proprietary').",
    )
    quality_class: ProvenanceQuality = Field(
        default=ProvenanceQuality.UNKNOWN,
        description="Quality / trust tier of this data source.",
    )
    is_synthetic: bool = Field(
        default=False,
        description=(
            "True if this data was generated, simulated, or synthesised "
            "rather than observed from the real world. "
            "Synthetic data must never drive live chartering decisions."
        ),
    )
    notes: str | None = Field(
        default=None,
        description="Free-text notes about this data source, caveats, or limitations.",
    )

    @model_validator(mode="after")
    def validate_synthetic_consistency(self) -> Provenance:
        """
        Enforce synthetic data safety:

        1. If is_synthetic=True, quality_class must be SYNTHETIC.
           Synthetic data must not masquerade as AUTHORITATIVE, LICENSED, etc.

        2. If quality_class=SYNTHETIC, is_synthetic must be True.
           The flag and the class must be consistent.
        """
        if self.is_synthetic and self.quality_class != ProvenanceQuality.SYNTHETIC:
            raise ValueError(
                f"Provenance consistency error: is_synthetic=True but "
                f"quality_class={self.quality_class!r}. "
                f"Synthetic data must use quality_class=SYNTHETIC. "
                f"Synthetic data must never masquerade as authoritative."
            )
        if self.quality_class == ProvenanceQuality.SYNTHETIC and not self.is_synthetic:
            raise ValueError(
                "Provenance consistency error: quality_class=SYNTHETIC but "
                "is_synthetic=False. Set is_synthetic=True for synthetic data."
            )
        return self

    @property
    def is_decision_safe(self) -> bool:
        """
        True if this provenance class may inform a chartering decision.

        SYNTHETIC and UNKNOWN sources must not drive decisions.
        """
        return self.quality_class not in (
            ProvenanceQuality.SYNTHETIC,
            ProvenanceQuality.UNKNOWN,
        )

    @property
    def trust_rank(self) -> int:
        """
        Numeric trust rank for ordering. Higher is better.
        AUTHORITATIVE=5, ..., UNKNOWN=0.
        """
        _rank = {
            ProvenanceQuality.AUTHORITATIVE: 5,
            ProvenanceQuality.PUBLIC_THIRD_PARTY: 4,
            ProvenanceQuality.LICENSED: 3,
            ProvenanceQuality.ENTERPRISE: 2,
            ProvenanceQuality.SYNTHETIC: 1,
            ProvenanceQuality.UNKNOWN: 0,
        }
        return _rank[self.quality_class]


# ── Convenience factory functions ────────────────────────────────────────────

SYNTHETIC_PROVENANCE = Provenance(
    source_name="TideForge Synthetic Data Generator",
    quality_class=ProvenanceQuality.SYNTHETIC,
    is_synthetic=True,
    notes=(
        "⚠ SYNTHETIC DATA — generated for development and testing only. "
        "Must never be used in live chartering decisions."
    ),
)

UNKNOWN_PROVENANCE = Provenance(
    quality_class=ProvenanceQuality.UNKNOWN,
    is_synthetic=False,
    notes="Provenance not yet established.",
)
