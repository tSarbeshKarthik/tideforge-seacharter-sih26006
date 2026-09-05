"""Tests for point-in-time features, baselines, splits, metrics, and promotion."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta

import pytest

from domain.ml_forecasting import ModelPromotionStatus, TargetFormulation
from forecasting.baselines import baseline_predictions
from forecasting.evaluation import (
    FinalTestGuard,
    make_chronological_plan,
    probabilistic_metrics,
    promotion_status,
    regression_metrics,
    repair_quantile_crossing,
)
from forecasting.features import FreightSeriesPoint, build_supervised_examples
from forecasting.source_ingestion import ExternalSeriesObservation


def _synthetic_points(count: int = 120) -> tuple[FreightSeriesPoint, ...]:
    start = date(2025, 1, 1)
    return tuple(
        FreightSeriesPoint(start + timedelta(days=index), 100.0 + index) for index in range(count)
    )


def test_features_and_target_use_observation_horizon_without_future_leakage() -> None:
    examples = build_supervised_examples(
        _synthetic_points(),
        horizon_observations=14,
        formulation=TargetFormulation.FUTURE_INDEX_LEVEL,
    )
    first = examples[0]
    assert first.origin_position == 30
    assert first.target_position == 44
    assert first.target_date - first.prediction_date == timedelta(days=14)
    assert first.target == 144.0
    features = dict(zip(first.feature_names, first.feature_values, strict=True))
    assert features["current_level"] == 130.0
    assert features["level_lag_30"] == 100.0
    assert 144.0 not in first.feature_values


def test_log_return_formulation_preserves_return_space() -> None:
    first = build_supervised_examples(
        _synthetic_points(),
        horizon_observations=14,
        formulation=TargetFormulation.FUTURE_LOG_RETURN,
    )[0]
    assert first.target == pytest.approx(math.log(144.0 / 130.0))


def test_external_feature_uses_only_latest_available_value() -> None:
    points = _synthetic_points()
    external = (
        ExternalSeriesObservation(
            series_id="WB_BRENT",
            period=date(2025, 1, 1),
            observed_at=datetime(2025, 1, 1, tzinfo=UTC),
            available_at=datetime(2025, 2, 1, tzinfo=UTC),
            value=70.0,
            unit="USD/bbl",
        ),
        ExternalSeriesObservation(
            series_id="WB_BRENT",
            period=date(2025, 2, 1),
            observed_at=datetime(2025, 2, 1, tzinfo=UTC),
            available_at=datetime(2025, 3, 1, tzinfo=UTC),
            value=80.0,
            unit="USD/bbl",
        ),
    )
    examples = build_supervised_examples(
        points,
        horizon_observations=14,
        formulation=TargetFormulation.FUTURE_INDEX_LEVEL,
        external_observations=external,
    )
    february = next(item for item in examples if item.prediction_date == date(2025, 2, 1))
    march = next(item for item in examples if item.prediction_date == date(2025, 3, 1))
    assert (
        dict(zip(february.feature_names, february.feature_values, strict=True))["external_WB_BRENT"]
        == 70.0
    )
    assert (
        dict(zip(march.feature_names, march.feature_values, strict=True))["external_WB_BRENT"]
        == 80.0
    )


def test_unsorted_or_duplicate_freight_history_is_rejected() -> None:
    points = _synthetic_points(50)
    with pytest.raises(ValueError, match="unique and chronological"):
        build_supervised_examples(
            (points[1], points[0], *points[2:]),
            formulation=TargetFormulation.FUTURE_INDEX_LEVEL,
        )


def test_level_and_return_baselines_include_required_naive_forecasts() -> None:
    level = build_supervised_examples(
        _synthetic_points(), formulation=TargetFormulation.FUTURE_INDEX_LEVEL
    )[0]
    returns = build_supervised_examples(
        _synthetic_points(), formulation=TargetFormulation.FUTURE_LOG_RETURN
    )[0]
    assert baseline_predictions(level, 14)["persistence"] == level.current_level
    assert baseline_predictions(returns, 14)["zero_return"] == 0.0


def test_chronological_plan_has_expanding_folds_and_horizon_embargo() -> None:
    plan = make_chronological_plan(
        300,
        horizon_observations=14,
        minimum_train_size=100,
        validation_size=28,
        final_test_size=56,
        step_size=28,
    )
    assert all(fold.train_start == 0 for fold in plan.folds)
    assert all(fold.validation_start - fold.train_end == 14 for fold in plan.folds)
    assert plan.final_test_start - plan.final_fit_end == 14
    assert plan.final_test_end == 300


def test_final_test_guard_is_consumable_exactly_once() -> None:
    guard = FinalTestGuard()
    guard.consume()
    assert guard.consumed
    with pytest.raises(RuntimeError, match="exactly once"):
        guard.consume()


def test_deterministic_and_probabilistic_metrics_are_exact() -> None:
    metrics = regression_metrics((1.0, 3.0), (2.0, 3.0))
    assert metrics.mae == 0.5
    assert metrics.rmse == pytest.approx(math.sqrt(0.5))
    probabilistic = probabilistic_metrics((5.0,), ((1.0, 3.0, 5.0, 7.0, 9.0),))
    assert probabilistic.p10_p90_coverage == 1.0
    assert probabilistic.mean_p10_p90_width == 8.0
    assert probabilistic.mean_pinball_loss >= 0


def test_quantile_crossing_is_repaired_monotonically() -> None:
    assert repair_quantile_crossing((9.0, 3.0, 5.0, 7.0, 1.0)) == (
        1.0,
        3.0,
        5.0,
        7.0,
        9.0,
    )


@pytest.mark.parametrize(
    ("model_mae", "expected"),
    [
        (8.0, ModelPromotionStatus.ML_WINNER),
        (12.0, ModelPromotionStatus.BASELINE_WINNER),
        (10.0, ModelPromotionStatus.NO_CLEAR_IMPROVEMENT),
    ],
)
def test_promotion_compares_ml_to_strongest_baseline(
    model_mae: float, expected: ModelPromotionStatus
) -> None:
    model = regression_metrics((0.0, model_mae * 2), (0.0, 0.0))
    baseline = regression_metrics((0.0, 20.0), (0.0, 0.0))
    status, strongest, _ = promotion_status(model, {"persistence": baseline})
    assert status == expected
    assert strongest == "persistence"
