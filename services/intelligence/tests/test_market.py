"""
Tests — Market, Forecasting, and Decision Model Validation
SIH2026 · SIH26006

Tests for ForecastDistribution percentile ordering,
CharterStrategy portfolio shares, and related models.
"""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from domain.enums import (
    ContractStructure,
    Currency,
    RiskProfile,
    VesselSizeClass,
)
from domain.market import (
    CharterStrategy,
    ForecastDistribution,
    MarketObservation,
    VoyageCandidate,
)
from domain.provenance import SYNTHETIC_PROVENANCE

# ── ForecastDistribution ──────────────────────────────────────────────────────

class TestForecastDistribution:
    def _valid_kwargs(self) -> dict[str, object]:
        return {
            "created_at": datetime.now(UTC),
            "forecast_horizon_date": date(2026, 12, 1),
            "vessel_size_class": VesselSizeClass.CAPESIZE,
            "p10_usd_per_mt": 12.00,
            "p25_usd_per_mt": 14.00,
            "p50_usd_per_mt": 16.00,
            "p75_usd_per_mt": 18.00,
            "p90_usd_per_mt": 22.00,
            "provenance": SYNTHETIC_PROVENANCE,
        }

    def test_valid_forecast(self) -> None:
        fd = ForecastDistribution(**self._valid_kwargs())
        assert fd.p50_usd_per_mt == 16.00

    def test_valid_equal_percentiles_allowed(self) -> None:
        """Equal adjacent percentiles are a degenerate but valid distribution."""
        kwargs = self._valid_kwargs()
        kwargs["p10_usd_per_mt"] = 15.0
        kwargs["p25_usd_per_mt"] = 15.0
        kwargs["p50_usd_per_mt"] = 15.0
        kwargs["p75_usd_per_mt"] = 15.0
        kwargs["p90_usd_per_mt"] = 15.0
        fd = ForecastDistribution(**kwargs)
        assert fd.p10_usd_per_mt == 15.0

    def test_p10_greater_than_p25_rejected(self) -> None:
        """p10 > p25 violates percentile ordering."""
        kwargs = self._valid_kwargs()
        kwargs["p10_usd_per_mt"] = 20.0  # > p25=14
        with pytest.raises(ValidationError, match="percentile ordering violated"):
            ForecastDistribution(**kwargs)

    def test_p25_greater_than_p50_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["p25_usd_per_mt"] = 20.0  # > p50=16
        with pytest.raises(ValidationError, match="percentile ordering violated"):
            ForecastDistribution(**kwargs)

    def test_p50_greater_than_p75_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["p50_usd_per_mt"] = 25.0  # > p75=18
        with pytest.raises(ValidationError, match="percentile ordering violated"):
            ForecastDistribution(**kwargs)

    def test_p75_greater_than_p90_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["p75_usd_per_mt"] = 30.0  # > p90=22
        with pytest.raises(ValidationError, match="percentile ordering violated"):
            ForecastDistribution(**kwargs)

    def test_negative_rate_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["p10_usd_per_mt"] = -5.0
        with pytest.raises(ValidationError):
            ForecastDistribution(**kwargs)

    def test_zero_rate_rejected(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["p10_usd_per_mt"] = 0.0
        with pytest.raises(ValidationError):
            ForecastDistribution(**kwargs)

    def test_non_usd_currency_rejected_for_usd_fields(self) -> None:
        kwargs = self._valid_kwargs()
        kwargs["currency"] = Currency.INR
        with pytest.raises(ValidationError, match="require currency=USD"):
            ForecastDistribution(**kwargs)


# ── CharterStrategy ───────────────────────────────────────────────────────────

class TestCharterStrategy:
    def test_valid_full_spot_strategy(self) -> None:
        s = CharterStrategy(
            name="Full Spot",
            spot_fraction=1.0,
            coa_fraction=0.0,
            time_charter_fraction=0.0,
            risk_profile=RiskProfile.COST_FOCUSED,
        )
        assert s.spot_fraction == 1.0

    def test_valid_mixed_strategy(self) -> None:
        s = CharterStrategy(
            name="50% COA + 50% Spot",
            spot_fraction=0.5,
            coa_fraction=0.5,
            time_charter_fraction=0.0,
            risk_profile=RiskProfile.BALANCED,
        )
        total = s.spot_fraction + s.coa_fraction + s.time_charter_fraction
        assert abs(total - 1.0) < 1e-9

    def test_shares_not_summing_to_one_rejected(self) -> None:
        with pytest.raises(ValidationError, match=r"portfolio shares must sum to 1\.0"):
            CharterStrategy(
                name="Invalid",
                spot_fraction=0.4,
                coa_fraction=0.4,
                time_charter_fraction=0.0,  # sum = 0.8
                risk_profile=RiskProfile.BALANCED,
            )

    def test_shares_summing_above_one_rejected(self) -> None:
        with pytest.raises(ValidationError, match=r"portfolio shares must sum to 1\.0"):
            CharterStrategy(
                name="Over-allocated",
                spot_fraction=0.6,
                coa_fraction=0.6,
                time_charter_fraction=0.0,  # sum = 1.2
                risk_profile=RiskProfile.BALANCED,
            )

    def test_fraction_above_one_rejected(self) -> None:
        with pytest.raises(ValidationError):
            CharterStrategy(
                name="Bad",
                spot_fraction=1.5,
                coa_fraction=0.0,
                time_charter_fraction=0.0,
                risk_profile=RiskProfile.BALANCED,
            )

    def test_negative_fraction_rejected(self) -> None:
        with pytest.raises(ValidationError):
            CharterStrategy(
                name="Negative",
                spot_fraction=-0.1,
                coa_fraction=1.1,
                time_charter_fraction=0.0,
                risk_profile=RiskProfile.BALANCED,
            )


# ── MarketObservation ─────────────────────────────────────────────────────────

class TestMarketObservation:
    def test_valid_observation_with_mt_rate(self) -> None:
        obs = MarketObservation(
            observed_at=datetime.now(UTC),
            observation_date=date(2026, 9, 1),
            vessel_size_class=VesselSizeClass.CAPESIZE,
            rate_usd_per_mt=15.50,
            provenance=SYNTHETIC_PROVENANCE,
        )
        assert obs.rate_usd_per_mt == 15.50

    def test_valid_observation_with_daily_rate_only(self) -> None:
        obs = MarketObservation(
            observed_at=datetime.now(UTC),
            observation_date=date(2026, 9, 1),
            vessel_size_class=VesselSizeClass.CAPESIZE,
            rate_usd_per_day=18_000.0,
            provenance=SYNTHETIC_PROVENANCE,
        )
        assert obs.rate_usd_per_day == 18_000.0

    def test_no_rate_at_all_rejected(self) -> None:
        with pytest.raises(ValidationError, match="at least one of"):
            MarketObservation(
                observed_at=datetime.now(UTC),
                observation_date=date(2026, 9, 1),
                vessel_size_class=VesselSizeClass.CAPESIZE,
                provenance=SYNTHETIC_PROVENANCE,
            )
    def test_negative_mt_rate_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MarketObservation(
                observed_at=datetime.now(UTC),
                observation_date=date(2026, 9, 1),
                vessel_size_class=VesselSizeClass.CAPESIZE,
                rate_usd_per_mt=-5.0,
                provenance=SYNTHETIC_PROVENANCE,
            )

    def test_non_usd_currency_rejected_for_usd_fields(self) -> None:
        with pytest.raises(ValidationError, match="require currency=USD"):
            MarketObservation(
                observed_at=datetime.now(UTC),
                observation_date=date(2026, 9, 1),
                vessel_size_class=VesselSizeClass.CAPESIZE,
                rate_usd_per_mt=15.50,
                currency=Currency.INR,
                provenance=SYNTHETIC_PROVENANCE,
            )


class TestVoyageCandidate:
    def test_delivery_probability_accepts_bounds(self) -> None:
        for probability in (0.0, 1.0):
            candidate = VoyageCandidate(
                procurement_requirement_id=uuid4(),
                vessel_size_class=VesselSizeClass.CAPESIZE,
                load_port_id=uuid4(),
                discharge_port_id=uuid4(),
                contract_structure=ContractStructure.SPOT,
                probability_of_on_time_delivery=probability,
            )
            assert candidate.probability_of_on_time_delivery == probability

    def test_delivery_probability_outside_bounds_rejected(self) -> None:
        with pytest.raises(ValidationError):
            VoyageCandidate(
                procurement_requirement_id=uuid4(),
                vessel_size_class=VesselSizeClass.CAPESIZE,
                load_port_id=uuid4(),
                discharge_port_id=uuid4(),
                contract_structure=ContractStructure.SPOT,
                probability_of_on_time_delivery=1.01,
            )
