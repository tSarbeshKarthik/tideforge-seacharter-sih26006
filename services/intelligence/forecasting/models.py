"""Compact deterministic point and quantile gradient-boosting models."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import GradientBoostingRegressor  # type: ignore[import-untyped]


def _matrix(rows: tuple[tuple[float, ...], ...]) -> NDArray[np.float64]:
    array = np.asarray(rows, dtype=np.float64)
    if array.ndim != 2 or array.shape[0] == 0 or array.shape[1] == 0:
        raise ValueError("Model feature matrix must be non-empty and two-dimensional.")
    if not np.isfinite(array).all():
        raise ValueError("Model feature matrix contains non-finite values.")
    return array


def _targets(values: tuple[float, ...]) -> NDArray[np.float64]:
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 1 or array.size == 0 or not np.isfinite(array).all():
        raise ValueError("Model targets must be a non-empty finite vector.")
    return array


@dataclass(frozen=True)
class FeatureAssociation:
    feature_name: str
    importance: float


@dataclass(frozen=True)
class IndividualAssociation:
    feature_name: str
    association_score: float


class GradientBoostingForecastModel:
    """Reproducible CPU gradient boosting with a small explainable configuration."""

    def __init__(
        self,
        *,
        random_seed: int,
        quantile: float | None = None,
        n_estimators: int = 80,
    ) -> None:
        if quantile is not None and not 0 < quantile < 1:
            raise ValueError("Quantile must be strictly between zero and one.")
        if n_estimators <= 0:
            raise ValueError("Estimator count must be positive.")
        self.random_seed = random_seed
        self.quantile = quantile
        self.n_estimators = n_estimators
        self._model: GradientBoostingRegressor | None = None
        self._feature_names: tuple[str, ...] = ()
        self._feature_means: NDArray[np.float64] | None = None

    def fit(
        self,
        rows: tuple[tuple[float, ...], ...],
        targets: tuple[float, ...],
        feature_names: tuple[str, ...],
    ) -> GradientBoostingForecastModel:
        matrix = _matrix(rows)
        target_array = _targets(targets)
        if matrix.shape[0] != target_array.size or matrix.shape[1] != len(feature_names):
            raise ValueError("Features, targets, and feature names have incompatible shapes.")
        model = GradientBoostingRegressor(
            loss="quantile" if self.quantile is not None else "absolute_error",
            alpha=self.quantile if self.quantile is not None else 0.9,
            learning_rate=0.04,
            n_estimators=self.n_estimators,
            max_depth=3,
            min_samples_leaf=12,
            max_features=0.9,
            random_state=self.random_seed,
        )
        model.fit(matrix, target_array)
        self._model = model
        self._feature_names = feature_names
        self._feature_means = matrix.mean(axis=0)
        return self

    def predict(self, rows: tuple[tuple[float, ...], ...]) -> tuple[float, ...]:
        if self._model is None:
            raise RuntimeError("Gradient-boosting model has not been fitted.")
        return tuple(float(value) for value in self._model.predict(_matrix(rows)))

    def global_feature_importance(self) -> tuple[FeatureAssociation, ...]:
        """Return impurity-reduction associations; importance is not causal evidence."""
        if self._model is None:
            raise RuntimeError("Gradient-boosting model has not been fitted.")
        rows = [
            FeatureAssociation(name, float(importance))
            for name, importance in zip(
                self._feature_names, self._model.feature_importances_, strict=True
            )
        ]
        return tuple(sorted(rows, key=lambda item: item.importance, reverse=True))

    def explain_one(self, row: tuple[float, ...]) -> tuple[IndividualAssociation, ...]:
        """Rank local feature associations; scores are not SHAP values or causal effects."""
        if self._model is None or self._feature_means is None:
            raise RuntimeError("Gradient-boosting model has not been fitted.")
        values = _matrix((row,))[0]
        scores = self._model.feature_importances_ * (values - self._feature_means)
        rows = [
            IndividualAssociation(name, float(score))
            for name, score in zip(self._feature_names, scores, strict=True)
        ]
        return tuple(sorted(rows, key=lambda item: abs(item.association_score), reverse=True))


class GradientBoostingQuantileBundle:
    QUANTILES = (0.10, 0.25, 0.50, 0.75, 0.90)

    def __init__(self, *, random_seed: int, n_estimators: int = 80) -> None:
        self.models = tuple(
            GradientBoostingForecastModel(
                random_seed=random_seed,
                quantile=quantile,
                n_estimators=n_estimators,
            )
            for quantile in self.QUANTILES
        )

    def fit(
        self,
        rows: tuple[tuple[float, ...], ...],
        targets: tuple[float, ...],
        feature_names: tuple[str, ...],
    ) -> GradientBoostingQuantileBundle:
        for model in self.models:
            model.fit(rows, targets, feature_names)
        return self

    def predict(
        self, rows: tuple[tuple[float, ...], ...]
    ) -> tuple[tuple[float, float, float, float, float], ...]:
        columns = tuple(model.predict(rows) for model in self.models)
        return tuple(
            (row[0], row[1], row[2], row[3], row[4])
            for row in zip(*columns, strict=True)
        )
