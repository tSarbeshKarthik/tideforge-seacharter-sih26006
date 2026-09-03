"""
Tests — Provenance Model Validation
SIH2026 · SIH26006

Critical tests for synthetic data safety and provenance integrity.
These tests enforce the core data integrity rules of TideForge.
"""

import pytest
from pydantic import ValidationError

from domain.enums import ProvenanceQuality
from domain.provenance import (
    SYNTHETIC_PROVENANCE,
    UNKNOWN_PROVENANCE,
    Provenance,
)


class TestProvenanceDefaults:
    def test_default_provenance_is_unknown(self) -> None:
        p = Provenance()
        assert p.quality_class == ProvenanceQuality.UNKNOWN
        assert p.is_synthetic is False

    def test_unknown_provenance_constant(self) -> None:
        assert UNKNOWN_PROVENANCE.quality_class == ProvenanceQuality.UNKNOWN
        assert UNKNOWN_PROVENANCE.is_synthetic is False

    def test_synthetic_provenance_constant(self) -> None:
        assert SYNTHETIC_PROVENANCE.quality_class == ProvenanceQuality.SYNTHETIC
        assert SYNTHETIC_PROVENANCE.is_synthetic is True


class TestSyntheticSafety:
    """
    CRITICAL: Synthetic data must not masquerade as authoritative.
    These tests enforce DR-6 and DR-7 from AGENTS.md.
    """

    def test_synthetic_flag_requires_synthetic_quality_class(self) -> None:
        """is_synthetic=True with quality_class=AUTHORITATIVE must fail."""
        with pytest.raises(
            ValidationError, match="Synthetic data must use quality_class=SYNTHETIC"
        ):
            Provenance(
                is_synthetic=True,
                quality_class=ProvenanceQuality.AUTHORITATIVE,
            )

    def test_synthetic_flag_requires_synthetic_class_licensed(self) -> None:
        """is_synthetic=True with quality_class=LICENSED must fail."""
        with pytest.raises(ValidationError):
            Provenance(
                is_synthetic=True,
                quality_class=ProvenanceQuality.LICENSED,
            )

    def test_synthetic_flag_requires_synthetic_class_public(self) -> None:
        """is_synthetic=True with quality_class=PUBLIC_THIRD_PARTY must fail."""
        with pytest.raises(ValidationError):
            Provenance(
                is_synthetic=True,
                quality_class=ProvenanceQuality.PUBLIC_THIRD_PARTY,
            )

    def test_synthetic_flag_requires_synthetic_class_enterprise(self) -> None:
        """is_synthetic=True with quality_class=ENTERPRISE must fail."""
        with pytest.raises(ValidationError):
            Provenance(
                is_synthetic=True,
                quality_class=ProvenanceQuality.ENTERPRISE,
            )

    def test_synthetic_quality_requires_synthetic_flag(self) -> None:
        """quality_class=SYNTHETIC with is_synthetic=False must fail."""
        with pytest.raises(ValidationError, match="Set is_synthetic=True"):
            Provenance(
                quality_class=ProvenanceQuality.SYNTHETIC,
                is_synthetic=False,
            )

    def test_valid_synthetic_provenance(self) -> None:
        """Both is_synthetic=True and quality_class=SYNTHETIC must succeed."""
        p = Provenance(
            quality_class=ProvenanceQuality.SYNTHETIC,
            is_synthetic=True,
            source_name="Test Generator",
        )
        assert p.is_synthetic is True
        assert p.quality_class == ProvenanceQuality.SYNTHETIC

    def test_valid_authoritative_provenance(self) -> None:
        p = Provenance(
            quality_class=ProvenanceQuality.AUTHORITATIVE,
            is_synthetic=False,
            source_name="Visakhapatnam Port Authority",
            publisher="Visakhapatnam Port Authority",
        )
        assert p.is_decision_safe is True

    def test_synthetic_is_not_decision_safe(self) -> None:
        assert SYNTHETIC_PROVENANCE.is_decision_safe is False

    def test_unknown_is_not_decision_safe(self) -> None:
        assert UNKNOWN_PROVENANCE.is_decision_safe is False

    def test_authoritative_is_decision_safe(self) -> None:
        p = Provenance(
            quality_class=ProvenanceQuality.AUTHORITATIVE,
            is_synthetic=False,
        )
        assert p.is_decision_safe is True


class TestTrustRanking:
    def test_authoritative_highest_rank(self) -> None:
        auth = Provenance(quality_class=ProvenanceQuality.AUTHORITATIVE, is_synthetic=False)
        synth = SYNTHETIC_PROVENANCE
        unknown = UNKNOWN_PROVENANCE
        assert auth.trust_rank > synth.trust_rank
        assert synth.trust_rank > unknown.trust_rank

    def test_ranking_order(self) -> None:
        ranks = {
            ProvenanceQuality.AUTHORITATIVE: Provenance(
                quality_class=ProvenanceQuality.AUTHORITATIVE, is_synthetic=False
            ).trust_rank,
            ProvenanceQuality.PUBLIC_THIRD_PARTY: Provenance(
                quality_class=ProvenanceQuality.PUBLIC_THIRD_PARTY, is_synthetic=False
            ).trust_rank,
            ProvenanceQuality.LICENSED: Provenance(
                quality_class=ProvenanceQuality.LICENSED, is_synthetic=False
            ).trust_rank,
            ProvenanceQuality.ENTERPRISE: Provenance(
                quality_class=ProvenanceQuality.ENTERPRISE, is_synthetic=False
            ).trust_rank,
            ProvenanceQuality.SYNTHETIC: SYNTHETIC_PROVENANCE.trust_rank,
            ProvenanceQuality.UNKNOWN: UNKNOWN_PROVENANCE.trust_rank,
        }
        assert ranks[ProvenanceQuality.AUTHORITATIVE] > ranks[ProvenanceQuality.PUBLIC_THIRD_PARTY]
        assert ranks[ProvenanceQuality.PUBLIC_THIRD_PARTY] > ranks[ProvenanceQuality.LICENSED]
        assert ranks[ProvenanceQuality.LICENSED] > ranks[ProvenanceQuality.ENTERPRISE]
        assert ranks[ProvenanceQuality.ENTERPRISE] > ranks[ProvenanceQuality.SYNTHETIC]
        assert ranks[ProvenanceQuality.SYNTHETIC] > ranks[ProvenanceQuality.UNKNOWN]
