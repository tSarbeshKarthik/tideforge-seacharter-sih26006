"""
Tests — Domain Entity Validation
SIH2026 · SIH26006

Tests for Port, Berth, Vessel, ProcurementRequirement.
Covers: geographic bounds, physical dimensions, tonnage, dates.
"""

from datetime import date

import pytest
from pydantic import ValidationError

from domain.entities import Port, ProcurementRequirement, Vessel
from domain.enums import CommodityType, RiskProfile, VesselSizeClass

# ── Port ──────────────────────────────────────────────────────────────────────

class TestPort:
    def _valid_port_kwargs(self) -> dict[str, object]:
        return {
            "un_locode": "INPAT",
            "name": "Paradip Port",
            "country_iso2": "IN",
            "latitude": 20.3166,
            "longitude": 86.6110,
        }

    def test_valid_port(self) -> None:
        p = Port(**self._valid_port_kwargs())
        assert p.un_locode == "INPAT"

    def test_latitude_too_high(self) -> None:
        kwargs = self._valid_port_kwargs()
        kwargs["latitude"] = 95.0
        with pytest.raises(ValidationError):
            Port(**kwargs)

    def test_latitude_too_low(self) -> None:
        kwargs = self._valid_port_kwargs()
        kwargs["latitude"] = -95.0
        with pytest.raises(ValidationError):
            Port(**kwargs)

    def test_longitude_too_high(self) -> None:
        kwargs = self._valid_port_kwargs()
        kwargs["longitude"] = 200.0
        with pytest.raises(ValidationError):
            Port(**kwargs)

    def test_longitude_too_low(self) -> None:
        kwargs = self._valid_port_kwargs()
        kwargs["longitude"] = -200.0
        with pytest.raises(ValidationError):
            Port(**kwargs)

    def test_invalid_locode_format(self) -> None:
        kwargs = self._valid_port_kwargs()
        kwargs["un_locode"] = "IN"  # too short
        with pytest.raises(ValidationError):
            Port(**kwargs)

    def test_invalid_country_code(self) -> None:
        kwargs = self._valid_port_kwargs()
        kwargs["country_iso2"] = "IND"  # should be 2 chars
        with pytest.raises(ValidationError):
            Port(**kwargs)

    def test_negative_draft_rejected(self) -> None:
        kwargs = self._valid_port_kwargs()
        kwargs["max_draft_metres"] = -5.0
        with pytest.raises(ValidationError):
            Port(**kwargs)

    def test_null_draft_is_acceptable(self) -> None:
        """Unknown physical fact must be null, not a fake value."""
        kwargs = self._valid_port_kwargs()
        kwargs["max_draft_metres"] = None
        p = Port(**kwargs)
        assert p.max_draft_metres is None

    def test_default_provenance_is_unknown(self) -> None:
        p = Port(**self._valid_port_kwargs())
        from domain.enums import ProvenanceQuality
        assert p.provenance.quality_class == ProvenanceQuality.UNKNOWN


# ── Vessel ────────────────────────────────────────────────────────────────────

class TestVessel:
    def _valid_vessel_kwargs(self) -> dict[str, object]:
        return {
            "name": "MV Test Vessel",
            "size_class": VesselSizeClass.CAPESIZE,
        }

    def test_valid_vessel(self) -> None:
        v = Vessel(**self._valid_vessel_kwargs())
        assert v.size_class == VesselSizeClass.CAPESIZE

    def test_negative_dwt_rejected(self) -> None:
        kwargs = self._valid_vessel_kwargs()
        kwargs["deadweight_tonnes"] = -100000.0
        with pytest.raises(ValidationError):
            Vessel(**kwargs)

    def test_zero_dwt_rejected(self) -> None:
        kwargs = self._valid_vessel_kwargs()
        kwargs["deadweight_tonnes"] = 0.0
        with pytest.raises(ValidationError):
            Vessel(**kwargs)

    def test_negative_loa_rejected(self) -> None:
        kwargs = self._valid_vessel_kwargs()
        kwargs["loa_metres"] = -200.0
        with pytest.raises(ValidationError):
            Vessel(**kwargs)

    def test_negative_beam_rejected(self) -> None:
        kwargs = self._valid_vessel_kwargs()
        kwargs["beam_metres"] = -30.0
        with pytest.raises(ValidationError):
            Vessel(**kwargs)

    def test_null_physical_facts_acceptable(self) -> None:
        """Unknown facts must be null, never fake zero."""
        v = Vessel(
            name="Unknown Vessel",
            size_class=VesselSizeClass.PANAMAX,
            deadweight_tonnes=None,
            loa_metres=None,
            beam_metres=None,
            draft_laden_metres=None,
        )
        assert v.deadweight_tonnes is None
        assert v.loa_metres is None

    def test_invalid_imo_number_format(self) -> None:
        kwargs = self._valid_vessel_kwargs()
        kwargs["imo_number"] = "12345"  # only 5 digits, needs 7
        with pytest.raises(ValidationError):
            Vessel(**kwargs)

    def test_valid_imo_number(self) -> None:
        kwargs = self._valid_vessel_kwargs()
        kwargs["imo_number"] = "9074729"
        v = Vessel(**kwargs)
        assert v.imo_number == "9074729"


# ── ProcurementRequirement ────────────────────────────────────────────────────

class TestProcurementRequirement:
    def _valid_kwargs(self) -> dict[str, object]:
        return {
            "reference": "PR-2026-001",
            "commodity": CommodityType.COKING_COAL,
            "required_volume_mt": 450_000.0,
            "requirement_date": date(2026, 9, 1),
            "laycan_start": date(2026, 10, 15),
            "laycan_end": date(2026, 10, 25),
            "required_delivery_by": date(2026, 11, 30),
            "risk_profile": RiskProfile.BALANCED,
        }

    def test_valid_requirement(self) -> None:
        pr = ProcurementRequirement(**self._valid_kwargs())
        assert pr.required_volume_mt == 450_000.0

    def test_negative_tonnage_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["required_volume_mt"] = -100.0
        with pytest.raises(ValidationError):
            ProcurementRequirement(**kwargs)

    def test_zero_tonnage_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["required_volume_mt"] = 0.0
        with pytest.raises(ValidationError):
            ProcurementRequirement(**kwargs)

    def test_laycan_end_before_start_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["laycan_start"] = date(2026, 10, 25)
        kwargs["laycan_end"] = date(2026, 10, 15)  # before start
        with pytest.raises(ValidationError, match="laycan_end"):
            ProcurementRequirement(**kwargs)

    def test_laycan_start_before_requirement_date_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["laycan_start"] = date(2026, 8, 31)
        with pytest.raises(ValidationError, match="laycan_start"):
            ProcurementRequirement(**kwargs)

    def test_delivery_before_laycan_end_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["required_delivery_by"] = date(2026, 10, 20)  # before laycan_end
        with pytest.raises(ValidationError, match="required_delivery_by"):
            ProcurementRequirement(**kwargs)

    def test_tolerance_out_of_range_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["tolerance_pct"] = 0.5  # > 0.20 max
        with pytest.raises(ValidationError):
            ProcurementRequirement(**kwargs)

    def test_negative_tolerance_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["tolerance_pct"] = -0.05
        with pytest.raises(ValidationError):
            ProcurementRequirement(**kwargs)

    def test_negative_budget_ceiling_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["budget_ceiling_usd_per_mt"] = -10.0
        with pytest.raises(ValidationError):
            ProcurementRequirement(**kwargs)

    def test_null_budget_ceiling_acceptable(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["budget_ceiling_usd_per_mt"] = None
        pr = ProcurementRequirement(**kwargs)
        assert pr.budget_ceiling_usd_per_mt is None

    def test_default_risk_profile_is_balanced(self) -> None:
        pr = ProcurementRequirement(**self._valid_kwargs())
        assert pr.risk_profile == RiskProfile.BALANCED
