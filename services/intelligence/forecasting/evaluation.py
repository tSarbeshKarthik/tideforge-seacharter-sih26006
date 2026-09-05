"""Chronological evaluation, embargo, metrics, and one-use final-test guard."""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import fmean

from domain.ml_forecasting import (
    ModelPromotionStatus,
    ProbabilisticMetrics,
    RegressionMetrics,
)


@dataclass(frozen=True)
class WalkForwardFold:
    train_start: int
    train_end: int
    validation_start: int
    validation_end: int


@dataclass(frozen=True)
class ChronologicalEvaluationPlan:
    folds: tuple[WalkForwardFold, ...]
    final_fit_end: int
    final_test_start: int
    final_test_end: int
    embargo_observations: int


def make_chronological_plan(
    observation_count: int,
    *,
    horizon_observations: int,
    minimum_train_size: int,
    validation_size: int,
    final_test_size: int,
    step_size: int | None = None,
) -> ChronologicalEvaluationPlan:
    """Create expanding folds and isolate the final holdout behind an embargo."""
    values = (horizon_observations, minimum_train_size, validation_size, final_test_size)
    if any(value <= 0 for value in values):
        raise ValueError("Evaluation sizes and horizon must be positive.")
    final_test_start = observation_count - final_test_size
    final_fit_end = final_test_start - horizon_observations
    first_validation_start = minimum_train_size + horizon_observations
    if final_fit_end - first_validation_start < validation_size:
        raise ValueError("Insufficient observations for train, validation, embargo, and test.")
    step = step_size or validation_size
    if step <= 0:
        raise ValueError("Walk-forward step must be positive.")
    folds: list[WalkForwardFold] = []
    validation_start = first_validation_start
    while validation_start + validation_size <= final_fit_end:
        folds.append(
            WalkForwardFold(
                train_start=0,
                train_end=validation_start - horizon_observations,
                validation_start=validation_start,
                validation_end=validation_start + validation_size,
            )
        )
        validation_start += step
    if not folds:
        raise ValueError("Evaluation plan produced no validation folds.")
    return ChronologicalEvaluationPlan(
        folds=tuple(folds),
        final_fit_end=final_fit_end,
        final_test_start=final_test_start,
        final_test_end=observation_count,
        embargo_observations=horizon_observations,
    )


class FinalTestGuard:
    """Stateful run guard preventing accidental repeated final-test evaluation."""

    def __init__(self) -> None:
        self._consumed = False

    @property
    def consumed(self) -> bool:
        return self._consumed

    def consume(self) -> None:
        if self._consumed:
            raise RuntimeError("Final chronological test may be consumed exactly once.")
        self._consumed = True


def regression_metrics(
    actual: tuple[float, ...], predicted: tuple[float, ...]
) -> RegressionMetrics:
    if not actual or len(actual) != len(predicted):
        raise ValueError("Metric inputs must be non-empty and equal length.")
    errors = [truth - estimate for truth, estimate in zip(actual, predicted, strict=True)]
    denominators = [
        abs(truth) + abs(estimate) for truth, estimate in zip(actual, predicted, strict=True)
    ]
    valid_smape = [
        200 * abs(error) / denominator
        for error, denominator in zip(errors, denominators, strict=True)
        if denominator > 0
    ]
    return RegressionMetrics(
        observations=len(actual),
        mae=fmean(abs(error) for error in errors),
        rmse=math.sqrt(fmean(error * error for error in errors)),
        smape=fmean(valid_smape) if valid_smape else None,
    )


def repair_quantile_crossing(values: tuple[float, float, float, float, float]) -> tuple[float, ...]:
    """Documented monotonic repair: sort the five independently predicted quantiles."""
    if any(not math.isfinite(value) for value in values):
        raise ValueError("Quantiles must be finite before monotonic repair.")
    return tuple(sorted(values))


def probabilistic_metrics(
    actual: tuple[float, ...],
    quantile_rows: tuple[tuple[float, float, float, float, float], ...],
) -> ProbabilisticMetrics:
    if not actual or len(actual) != len(quantile_rows):
        raise ValueError("Probabilistic metric inputs must be non-empty and equal length.")
    alphas = (0.10, 0.25, 0.50, 0.75, 0.90)
    losses: list[float] = []
    covered = 0
    widths: list[float] = []
    for truth, raw_row in zip(actual, quantile_rows, strict=True):
        row = repair_quantile_crossing(raw_row)
        widths.append(row[4] - row[0])
        covered += int(row[0] <= truth <= row[4])
        for alpha, estimate in zip(alphas, row, strict=True):
            error = truth - estimate
            losses.append(max(alpha * error, (alpha - 1) * error))
    return ProbabilisticMetrics(
        observations=len(actual),
        mean_pinball_loss=fmean(losses),
        p10_p90_coverage=covered / len(actual),
        mean_p10_p90_width=fmean(widths),
    )


def promotion_status(
    model: RegressionMetrics,
    baselines: dict[str, RegressionMetrics],
    *,
    minimum_relative_improvement: float = 0.01,
) -> tuple[ModelPromotionStatus, str, float | None]:
    if not baselines:
        raise ValueError("Promotion requires at least one baseline.")
    strongest_name, strongest = min(baselines.items(), key=lambda item: item[1].mae)
    if strongest.mae == 0:
        status = (
            ModelPromotionStatus.NO_CLEAR_IMPROVEMENT
            if model.mae == 0
            else ModelPromotionStatus.BASELINE_WINNER
        )
        return status, strongest_name, None
    relative_change = (strongest.mae - model.mae) / strongest.mae
    if relative_change >= minimum_relative_improvement:
        status = ModelPromotionStatus.ML_WINNER
    elif relative_change <= -minimum_relative_improvement:
        status = ModelPromotionStatus.BASELINE_WINNER
    else:
        status = ModelPromotionStatus.NO_CLEAR_IMPROVEMENT
    return status, strongest_name, relative_change
