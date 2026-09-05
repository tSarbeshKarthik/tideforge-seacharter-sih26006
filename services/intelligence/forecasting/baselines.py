"""Defensible forecast baselines evaluated before machine learning."""

from __future__ import annotations

import math
from itertools import pairwise
from statistics import fmean

from domain.ml_forecasting import TargetFormulation
from forecasting.features import SupervisedExample


def baseline_predictions(example: SupervisedExample, horizon_observations: int) -> dict[str, float]:
    history = example.history_values
    if example.formulation == TargetFormulation.FUTURE_INDEX_LEVEL:
        recent_span = min(5, len(history) - 1)
        momentum = (
            example.current_level
            + horizon_observations
            * (example.current_level - history[-1 - recent_span])
            / recent_span
        )
        return {
            "persistence": example.current_level,
            "historical_mean": fmean(history),
            "momentum": momentum,
            "rolling_mean_14": fmean(history[-14:]),
        }
    log_returns = [math.log(later / earlier) for earlier, later in pairwise(history)]
    recent_span = min(5, len(log_returns))
    return {
        "zero_return": 0.0,
        "historical_mean_return": fmean(log_returns) * horizon_observations,
        "momentum_return": fmean(log_returns[-recent_span:]) * horizon_observations,
    }
