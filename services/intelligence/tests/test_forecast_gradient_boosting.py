"""Offline deterministic tests for the gradient-boosting integration."""

from __future__ import annotations

import pytest

from forecasting.evaluation import repair_quantile_crossing
from forecasting.models import (
    GradientBoostingForecastModel,
    GradientBoostingQuantileBundle,
)


def _synthetic_training_data() -> tuple[
    tuple[tuple[float, ...], ...], tuple[float, ...], tuple[str, ...]
]:
    rows = tuple(
        (float(index), float(index % 7), float(index % 12)) for index in range(160)
    )
    targets = tuple(10.0 + 0.5 * row[0] - 0.2 * row[1] for row in rows)
    return rows, targets, ("trend", "weekday", "month")


def test_gradient_boosting_is_reproducible_for_fixed_seed() -> None:
    rows, targets, names = _synthetic_training_data()
    first = GradientBoostingForecastModel(random_seed=26006, n_estimators=30).fit(
        rows, targets, names
    )
    second = GradientBoostingForecastModel(random_seed=26006, n_estimators=30).fit(
        rows, targets, names
    )
    assert first.predict(rows[-10:]) == pytest.approx(second.predict(rows[-10:]))


def test_gradient_boosting_explainability_is_association_not_causal_output() -> None:
    rows, targets, names = _synthetic_training_data()
    model = GradientBoostingForecastModel(random_seed=26006, n_estimators=20).fit(
        rows, targets, names
    )
    importance = model.global_feature_importance()
    explanation = model.explain_one(rows[-1])
    assert {item.feature_name for item in importance} == set(names)
    assert {item.feature_name for item in explanation} == set(names)
    assert importance[0].importance >= importance[-1].importance


def test_quantile_boosting_returns_five_repairable_quantiles() -> None:
    rows, targets, names = _synthetic_training_data()
    predictions = GradientBoostingQuantileBundle(
        random_seed=26006, n_estimators=20
    ).fit(rows, targets, names).predict(rows[-2:])
    assert len(predictions) == 2
    assert all(len(row) == 5 for row in predictions)
    assert all(
        tuple(sorted(repair_quantile_crossing(row))) == repair_quantile_crossing(row)
        for row in predictions
    )
