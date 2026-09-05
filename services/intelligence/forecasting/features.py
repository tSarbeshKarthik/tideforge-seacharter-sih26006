"""Point-in-time feature engineering for observation-horizon freight forecasts."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from statistics import fmean, pstdev

from domain.ml_forecasting import TargetFormulation
from forecasting.source_ingestion import ExternalSeriesObservation

FEATURE_SET_VERSION = "freight-pit-v1"
LAGS = (1, 2, 3, 5, 7, 14, 21, 30)


@dataclass(frozen=True)
class FreightSeriesPoint:
    observed_on: date
    value: float


@dataclass(frozen=True)
class SupervisedExample:
    prediction_date: date
    target_date: date
    origin_position: int
    target_position: int
    formulation: TargetFormulation
    target: float
    current_level: float
    feature_names: tuple[str, ...]
    feature_values: tuple[float, ...]
    history_values: tuple[float, ...]


def _latest_available_external(
    observations: tuple[ExternalSeriesObservation, ...], as_of: date
) -> dict[str, ExternalSeriesObservation]:
    latest: dict[str, ExternalSeriesObservation] = {}
    for item in observations:
        if item.value is None or item.available_at.date() > as_of:
            continue
        prior = latest.get(item.series_id)
        if prior is None or item.available_at > prior.available_at:
            latest[item.series_id] = item
    return latest


def build_supervised_examples(
    points: tuple[FreightSeriesPoint, ...],
    *,
    horizon_observations: int = 14,
    formulation: TargetFormulation,
    external_observations: tuple[ExternalSeriesObservation, ...] = (),
) -> tuple[SupervisedExample, ...]:
    """Build features using only facts available at each prediction observation."""
    if horizon_observations <= 0:
        raise ValueError("Forecast horizon must be a positive observation count.")
    ordered = tuple(sorted(points, key=lambda item: item.observed_on))
    if ordered != points or len({item.observed_on for item in points}) != len(points):
        raise ValueError("Freight points must be unique and chronological.")
    if any(item.value <= 0 or not math.isfinite(item.value) for item in points):
        raise ValueError("Freight index levels must be finite and positive.")
    minimum_origin = max(LAGS)
    external_series_ids = tuple(sorted({item.series_id for item in external_observations}))
    examples: list[SupervisedExample] = []
    for origin in range(minimum_origin, len(points) - horizon_observations):
        target_position = origin + horizon_observations
        current = points[origin].value
        future = points[target_position].value
        values: dict[str, float] = {"current_level": current}
        values.update({f"level_lag_{lag}": points[origin - lag].value for lag in LAGS})
        for lag in (1, 2, 3, 5, 7, 14):
            prior = points[origin - lag].value
            values[f"log_return_{lag}"] = math.log(current / prior)
        for window in (5, 14, 30):
            history = [item.value for item in points[origin - window + 1 : origin + 1]]
            values[f"rolling_mean_{window}"] = fmean(history)
            log_returns = [
                math.log(later / earlier) for earlier, later in pairwise(history)
            ]
            values[f"rolling_volatility_{window}"] = (
                pstdev(log_returns) if len(log_returns) > 1 else 0.0
            )
        month_angle = 2 * math.pi * (points[origin].observed_on.month - 1) / 12
        weekday_angle = 2 * math.pi * points[origin].observed_on.weekday() / 7
        values.update(
            {
                "month_sin": math.sin(month_angle),
                "month_cos": math.cos(month_angle),
                "weekday_sin": math.sin(weekday_angle),
                "weekday_cos": math.cos(weekday_angle),
            }
        )
        latest_external = _latest_available_external(
            external_observations, points[origin].observed_on
        )
        if any(series_id not in latest_external for series_id in external_series_ids):
            continue
        for series_id, item in sorted(latest_external.items()):
            if item.observed_at.date() > points[origin].observed_on:
                raise ValueError("External feature observation leaks beyond prediction date.")
            assert item.value is not None
            values[f"external_{series_id}"] = item.value
        target = (
            future
            if formulation == TargetFormulation.FUTURE_INDEX_LEVEL
            else math.log(future / current)
        )
        names = tuple(sorted(values))
        examples.append(
            SupervisedExample(
                prediction_date=points[origin].observed_on,
                target_date=points[target_position].observed_on,
                origin_position=origin,
                target_position=target_position,
                formulation=formulation,
                target=target,
                current_level=current,
                feature_names=names,
                feature_values=tuple(values[name] for name in names),
                history_values=tuple(item.value for item in points[: origin + 1]),
            )
        )
    return tuple(examples)
