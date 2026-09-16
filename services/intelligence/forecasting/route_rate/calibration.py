"""Held-out conformalized quantile calibration; empirical temporal evidence, no IID guarantee."""

import math
from statistics import mean

import numpy as np

from domain.route_rate_forecasting import CalibrationResult, PromotionPolicy
from forecasting.route_rate.evaluation import quantile_metrics
from forecasting.route_rate.features import FeatureRow, TrainingExample
from forecasting.route_rate.models import NumericModel, predict_numeric


def raw_quantiles(
    models: tuple[NumericModel, ...], row: FeatureRow
) -> tuple[float, float, float] | None:
    if len(models) != 3 or tuple(m.quantile for m in models) != (0.1, 0.5, 0.9):
        return None
    try:
        values = tuple(predict_numeric(m, row) for m in models)
    except ValueError:
        return None
    if (
        any(not math.isfinite(v) or v <= 0 for v in values)
        or not values[0] <= values[1] <= values[2]
    ):
        return None
    return values[0], values[1], values[2]


def calibrated_band(
    models: tuple[NumericModel, ...], row: FeatureRow, correction: float | None
) -> tuple[float, float, float] | None:
    raw = raw_quantiles(models, row)
    if raw is None or correction is None or raw[0] - correction <= 0:
        return None
    return raw[0] - correction, raw[1], raw[2] + correction


def calibrate(
    models: tuple[NumericModel, ...], examples: tuple[TrainingExample, ...], policy: PromotionPolicy
) -> CalibrationResult:
    empty = quantile_metrics((), ())
    raw = tuple(raw_quantiles(models, e.features) for e in examples)
    if len({e.group_id for e in examples}) < policy.minimum_calibration_observations or any(
        b is None for b in raw
    ):
        return CalibrationResult(
            status="POINT_ONLY",
            correction_usd_per_mt=None,
            sample_count=len(examples),
            metrics=empty,
            reasons=("INSUFFICIENT_CALIBRATION_OR_QUANTILE_CROSSING",),
        )
    actual = tuple(e.fixture.freight_rate_usd_per_mt for e in examples)
    grouped: dict[str, float] = {}
    for example, y, band in zip(examples, actual, raw, strict=True):
        assert band is not None
        residual = max(band[0] - y, y - band[2])
        grouped[example.group_id] = max(grouped.get(example.group_id, residual), residual)
    residuals = sorted(grouped.values())
    rank = math.ceil((len(residuals) + 1) * 0.8)
    if rank > len(residuals):
        return CalibrationResult(
            status="POINT_ONLY",
            correction_usd_per_mt=None,
            sample_count=len(examples),
            metrics=empty,
            reasons=("INSUFFICIENT_CONFORMAL_RANK",),
        )
    correction = max(0.0, residuals[rank - 1])
    bands = tuple(calibrated_band(models, e.features, correction) for e in examples)
    metrics = quantile_metrics(actual, bands)
    acceptable = (
        all(b is not None for b in bands)
        and metrics.coverage_p10_p90 is not None
        and metrics.coverage_p10_p90 >= policy.minimum_interval_coverage
        and metrics.mean_width_usd_per_mt is not None
        and metrics.mean_width_usd_per_mt <= mean(actual) * policy.maximum_interval_width_fraction
        and np.isfinite(correction)
    )
    return CalibrationResult(
        status="CALIBRATED" if acceptable else "POINT_ONLY",
        correction_usd_per_mt=correction if acceptable else None,
        sample_count=len(examples),
        metrics=metrics,
        reasons=() if acceptable else ("CALIBRATION_POLICY_FAILED",),
    )
