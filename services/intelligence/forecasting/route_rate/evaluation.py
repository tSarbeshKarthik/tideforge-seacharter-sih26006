"""Out-of-sample metrics in original USD/MT; never a regression accuracy percentage."""

import math
from dataclasses import dataclass
from statistics import mean, median
from typing import cast

from domain.route_rate_forecasting import (
    CandidateSpec,
    ErrorMetrics,
    ModelEvaluation,
    QuantileMetrics,
    RouteRateScope,
    SegmentMetrics,
    SegmentStatus,
)
from forecasting.route_rate.dataset import segment_for
from forecasting.route_rate.features import TrainingExample


@dataclass(frozen=True)
class Prediction:
    example: TrainingExample
    value: float | None


def error_metrics(predictions: tuple[Prediction, ...]) -> ErrorMetrics:
    available = [
        p for p in predictions if p.value is not None and math.isfinite(p.value) and p.value > 0
    ]
    absolute = [
        abs(p.example.fixture.freight_rate_usd_per_mt - cast(float, p.value)) for p in available
    ]
    directions = []
    for p in available:
        previous = p.example.features.numeric[0]
        if previous is not None:
            actual = p.example.fixture.freight_rate_usd_per_mt - previous
            predicted = cast(float, p.value) - previous
            directions.append((actual > 0) - (actual < 0) == (predicted > 0) - (predicted < 0))
    return ErrorMetrics(
        sample_count=len(available),
        mae_usd_per_mt=mean(absolute) if absolute else None,
        rmse_usd_per_mt=math.sqrt(mean(v * v for v in absolute)) if absolute else None,
        median_absolute_error_usd_per_mt=median(absolute) if absolute else None,
        mape_fraction=mean(
            abs(p.example.fixture.freight_rate_usd_per_mt - cast(float, p.value))
            / p.example.fixture.freight_rate_usd_per_mt
            for p in available
        )
        if available
        else None,
        directional_agreement_fraction=mean(directions) if directions else None,
        directional_sample_count=len(directions),
    )


def evaluate_predictions(
    spec: CandidateSpec,
    predictions: tuple[Prediction, ...],
    training: tuple[TrainingExample, ...],
    scope: RouteRateScope,
) -> ModelEvaluation:
    segments = []
    for segment in scope.segments:
        segment_predictions = tuple(
            p for p in predictions if segment_for(p.example.fixture) == segment
        )
        count = len({e.group_id for e in training if segment_for(e.fixture) == segment})
        metrics = error_metrics(segment_predictions)
        test_count = len({p.example.group_id for p in segment_predictions if p.value is not None})
        status: SegmentStatus = (
            "SUPPORTED"
            if count >= scope.minimum_segment_observations
            and test_count >= scope.minimum_segment_test_observations
            else "SPARSE"
            if count < scope.minimum_segment_observations
            else "NOT_VALIDATED"
        )
        segments.append(
            SegmentMetrics(
                segment_key=segment.key(),
                status=status,
                training_count=count,
                metrics=metrics,
                unique_fixture_count=test_count,
            )
        )
    metrics = error_metrics(predictions)
    return ModelEvaluation(
        candidate_id=spec.candidate_id,
        role=spec.role,
        complete=bool(predictions) and metrics.sample_count == len(predictions),
        unique_fixture_count=len({p.example.group_id for p in predictions if p.value is not None}),
        metrics=metrics,
        segments=tuple(segments),
    )


def quantile_metrics(
    actual: tuple[float, ...], bands: tuple[tuple[float, float, float] | None, ...]
) -> QuantileMetrics:
    pairs = [(y, b) for y, b in zip(actual, bands, strict=True) if b is not None]

    def pinball(q: float, index: int) -> float | None:
        return (
            mean(max(q * (y - b[index]), (q - 1) * (y - b[index])) for y, b in pairs)
            if pairs
            else None
        )

    return QuantileMetrics(
        sample_count=len(pairs),
        pinball_p10=pinball(0.1, 0),
        pinball_p50=pinball(0.5, 1),
        pinball_p90=pinball(0.9, 2),
        coverage_p10_p90=mean(b[0] <= y <= b[2] for y, b in pairs) if pairs else None,
        mean_width_usd_per_mt=mean(b[2] - b[0] for _, b in pairs) if pairs else None,
    )
