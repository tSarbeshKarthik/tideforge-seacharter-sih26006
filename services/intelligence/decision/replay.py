"""Point-in-time historical Panamax market-regime replay adapter."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from decision.engine import evaluate_charter_decision
from domain.decision_intelligence import (
    CharterDecisionRequest,
    CharterDecisionResult,
    MarketDirectionReplayResult,
    MarketRegimeSignal,
)
from domain.enums import VesselSizeClass
from domain.freight_forecasting import FreightMeasureType, FreightUnit
from domain.ml_forecasting import (
    ForecastAvailabilityStatus,
    FreightForecastExecutionRequest,
    ModelPromotionStatus,
    TargetUseStatus,
)
from forecasting.runtime import forecast_from_registry, load_model_registry


def build_historical_regime_signal(as_of: datetime) -> MarketRegimeSignal:
    """Load only a checksum-verified archived feature snapshot for the supplied as-of."""
    request = FreightForecastExecutionRequest(
        dataset_id="MENDELEY-T76CKH2YGG-V1-PI",
        model_id="gradient-boosting-panamax-pi-h14",
        target_series_id="PI",
        target_measure=FreightMeasureType.MARKET_INDEX,
        target_unit=FreightUnit.INDEX_POINTS,
        route_id=None,
        vessel_class=VesselSizeClass.PANAMAX,
        as_of=as_of,
        horizon_observations=14,
    )
    result = forecast_from_registry(request, load_model_registry())
    if (
        result.status != ForecastAvailabilityStatus.AVAILABLE
        or result.distribution is None
        or result.target_timestamp is None
        or result.current_index_points is None
        or result.dataset_version is None
        or result.dataset_source_reference is None
        or result.target_use_status != TargetUseStatus.RESEARCH_EVALUATION_ONLY
        or result.promotion_status != ModelPromotionStatus.BASELINE_WINNER
    ):
        raise ValueError("No point-in-time-safe archived Panamax regime signal exists.")
    distribution = result.distribution
    return MarketRegimeSignal(
        as_of=as_of,
        target_date=result.target_timestamp,
        current_index_points=result.current_index_points,
        p10_index_points=distribution.p10,
        p25_index_points=distribution.p25,
        p50_index_points=distribution.p50,
        p75_index_points=distribution.p75,
        p90_index_points=distribution.p90,
        promotion_status="BASELINE_WINNER",
        dataset_id=request.dataset_id,
        dataset_version=result.dataset_version,
        dataset_doi=result.dataset_source_reference,
        target_use_status="RESEARCH_EVALUATION_ONLY",
    )


def evaluate_historical_decision_replay(
    request: CharterDecisionRequest,
) -> CharterDecisionResult:
    """Attach only the archived as-of signal, then run the normal quantitative engine."""
    if request.market_regime_signal is not None:
        raise ValueError("Historical replay constructs its own point-in-time regime signal.")
    signal = build_historical_regime_signal(request.as_of)
    return evaluate_charter_decision(request.model_copy(update={"market_regime_signal": signal}))


def _direction(start: float, end: float) -> Literal["UP", "DOWN", "FLAT"]:
    if end > start:
        return "UP"
    if end < start:
        return "DOWN"
    return "FLAT"


def compare_market_direction(
    signal: MarketRegimeSignal,
    *,
    realized_date: date,
    realized_index_points: float,
) -> MarketDirectionReplayResult:
    """Compare index direction only; never infer route freight or savings."""
    if realized_date < signal.target_date.date():
        raise ValueError("Realized replay date cannot precede the forecast target date.")
    forecast_direction = _direction(signal.current_index_points, signal.p50_index_points)
    realized_direction = _direction(signal.current_index_points, realized_index_points)
    return MarketDirectionReplayResult(
        as_of=signal.as_of,
        forecast_target_date=signal.target_date,
        realized_date=realized_date,
        forecast_direction=forecast_direction,
        realized_direction=realized_direction,
        direction_match=forecast_direction == realized_direction,
        realized_index_points=realized_index_points,
    )
