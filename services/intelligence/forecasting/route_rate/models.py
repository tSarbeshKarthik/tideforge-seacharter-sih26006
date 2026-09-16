"""Fold-local preprocessing and transparent numeric sklearn exports. Never loads pickle."""

from typing import Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, model_validator
from sklearn.ensemble import GradientBoostingRegressor  # type: ignore[import-untyped]
from sklearn.linear_model import Ridge  # type: ignore[import-untyped]

from domain.external_planning import PlanningModel
from domain.route_rate_forecasting import CandidateSpec
from forecasting.route_rate.baselines import baseline_prediction
from forecasting.route_rate.features import FeatureRow, TrainingExample

Array = NDArray[np.float64]


class EncoderState(PlanningModel):
    names: tuple[str, ...]
    units: tuple[str, ...]
    active_numeric: tuple[int, ...]
    medians: tuple[float, ...]
    means: tuple[float, ...]
    scales: tuple[float, ...]
    minimums: tuple[float, ...]
    maximums: tuple[float, ...]
    missing_supported: tuple[bool, ...]
    categories: tuple[tuple[str, ...], ...]

    @model_validator(mode="after")
    def dimensions(self) -> "EncoderState":
        n = len(self.active_numeric)
        if (
            len(self.names) != len(self.units)
            or len(set(self.active_numeric)) != n
            or any(i < 0 or i >= len(self.names) for i in self.active_numeric)
            or not len(self.medians)
            == len(self.means)
            == len(self.scales)
            == len(self.minimums)
            == len(self.maximums)
            == len(self.missing_supported)
            == n
            or any(s <= 0 for s in self.scales)
            or any(not c or len(set(c)) != len(c) for c in self.categories)
        ):
            raise ValueError("Invalid encoder dimensions or scales.")
        return self

    @property
    def width(self) -> int:
        return 2 * len(self.active_numeric) + sum(len(c) for c in self.categories)


class TreeState(PlanningModel):
    left: tuple[int, ...]
    right: tuple[int, ...]
    feature: tuple[int, ...]
    threshold: tuple[float, ...]
    value: tuple[float, ...]

    @model_validator(mode="after")
    def acyclic(self) -> "TreeState":
        n = len(self.left)
        if (
            not n
            or not len(self.right)
            == len(self.feature)
            == len(self.threshold)
            == len(self.value)
            == n
        ):
            raise ValueError("Invalid tree dimensions.")
        for i, (left, right) in enumerate(zip(self.left, self.right, strict=True)):
            if (left, right) == (-1, -1):
                continue
            if not (i < left < n and i < right < n and left != right and self.feature[i] >= 0):
                raise ValueError("Invalid or cyclic tree child references.")
        return self


class NumericModel(PlanningModel):
    format_version: Literal["route-rate-numeric-1.0"] = "route-rate-numeric-1.0"
    spec: CandidateSpec
    encoder: EncoderState | None
    intercept: float
    coefficients: tuple[float, ...] = ()
    trees: tuple[TreeState, ...] = ()
    quantile: float | None = Field(default=None, gt=0, lt=1)
    target_transform: Literal["NONE_USD_PER_MT"] = "NONE_USD_PER_MT"

    @model_validator(mode="after")
    def integrity(self) -> "NumericModel":
        if self.spec.kind in ("RIDGE", "GRADIENT_BOOSTING"):
            if self.encoder is None:
                raise ValueError("Supervised model requires a fitted encoder.")
            width = self.encoder.width
            if self.spec.kind == "RIDGE" and (
                len(self.coefficients) != width or self.trees or self.quantile is not None
            ):
                raise ValueError("Invalid ridge dimensions.")
            if self.spec.kind == "GRADIENT_BOOSTING" and (
                not self.trees
                or self.coefficients
                or any(
                    t.feature[i] >= width
                    for t in self.trees
                    for i in range(len(t.left))
                    if t.left[i] != -1
                )
            ):
                raise ValueError("Invalid boosting dimensions.")
        elif (
            self.encoder is not None or self.trees or self.coefficients or self.quantile is not None
        ):
            raise ValueError("Naive baseline cannot contain fitted model state.")
        return self


def fit_encoder(rows: tuple[FeatureRow, ...]) -> EncoderState:
    if not rows or any((r.names, r.units) != (rows[0].names, rows[0].units) for r in rows):
        raise ValueError("Empty or incompatible feature matrix.")
    raw = np.array([[np.nan if v is None else v for v in row.numeric] for row in rows], dtype=float)
    active = np.flatnonzero(~np.all(np.isnan(raw), axis=0))
    values = raw[:, active]
    medians = np.nanmedian(values, axis=0)
    filled = np.where(np.isnan(values), medians, values)
    scales = filled.std(axis=0)
    scales[scales == 0] = 1.0
    categories = tuple(
        tuple(sorted({row.categories[i] for row in rows})) for i in range(len(rows[0].categories))
    )
    return EncoderState(
        names=rows[0].names,
        units=rows[0].units,
        active_numeric=tuple(int(i) for i in active),
        medians=tuple(medians),
        means=tuple(filled.mean(axis=0)),
        scales=tuple(scales),
        minimums=tuple(np.nanmin(values, axis=0)),
        maximums=tuple(np.nanmax(values, axis=0)),
        missing_supported=tuple(bool(v) for v in np.any(np.isnan(values), axis=0)),
        categories=categories,
    )


def transform(encoder: EncoderState, rows: tuple[FeatureRow, ...]) -> Array:
    output = []
    for row in rows:
        if (row.names, row.units) != (encoder.names, encoder.units) or len(row.categories) != len(
            encoder.categories
        ):
            raise ValueError("Feature schema mismatch.")
        values = []
        missing = []
        for j, i in enumerate(encoder.active_numeric):
            value = row.numeric[i]
            if value is None and not encoder.missing_supported[j]:
                raise ValueError("MISSING_FEATURE: missingness not observed in training.")
            missing.append(float(value is None))
            values.append(
                ((encoder.medians[j] if value is None else value) - encoder.means[j])
                / encoder.scales[j]
            )
        for actual, categories in zip(row.categories, encoder.categories, strict=True):
            if actual not in categories:
                raise ValueError("OUT_OF_SCOPE: unseen categorical feature.")
        categories_encoded = [
            float(actual == item)
            for actual, categories in zip(row.categories, encoder.categories, strict=True)
            for item in categories
        ]
        output.append(values + missing + categories_encoded)
    return np.asarray(output, dtype=np.float64)


def fit_model(
    spec: CandidateSpec,
    examples: tuple[TrainingExample, ...],
    seed: int,
    *,
    quantile: float | None = None,
) -> NumericModel:
    if spec.kind not in ("RIDGE", "GRADIENT_BOOSTING"):
        return NumericModel(spec=spec, encoder=None, intercept=0)
    if len(examples) < 2:
        raise ValueError("Insufficient training examples.")
    rows = tuple(e.features for e in examples)
    encoder = fit_encoder(rows)
    x = transform(encoder, rows)
    y = np.array([e.fixture.freight_rate_usd_per_mt for e in examples])
    if spec.kind == "RIDGE":
        model = Ridge(alpha=spec.ridge_alpha, solver="svd").fit(x, y)
        return NumericModel(
            spec=spec,
            encoder=encoder,
            intercept=float(model.intercept_),
            coefficients=tuple(float(v) for v in model.coef_),
        )
    tree_model = GradientBoostingRegressor(
        loss="quantile" if quantile is not None else "squared_error",
        alpha=quantile or 0.9,
        n_estimators=spec.estimators,
        max_depth=spec.max_depth,
        learning_rate=spec.learning_rate,
        min_samples_leaf=spec.minimum_leaf,
        random_state=seed,
        subsample=1.0,
    ).fit(x, y)
    trees = tuple(
        TreeState(
            left=tuple(int(v) for v in estimator[0].tree_.children_left),
            right=tuple(int(v) for v in estimator[0].tree_.children_right),
            feature=tuple(int(v) for v in estimator[0].tree_.feature),
            threshold=tuple(float(v) for v in estimator[0].tree_.threshold),
            value=tuple(float(v) for v in estimator[0].tree_.value[:, 0, 0]),
        )
        for estimator in tree_model.estimators_
    )
    result = NumericModel(
        spec=spec,
        encoder=encoder,
        intercept=float(tree_model.init_.constant_[0, 0]),
        trees=trees,
        quantile=quantile,
    )
    # Export is verified against the installed sklearn implementation before any artifact exists.
    native = np.asarray(tree_model.predict(x), dtype=float)
    exported = np.array([predict_numeric(result, row) for row in rows], dtype=float)
    if not np.allclose(native, exported, rtol=1e-12, atol=1e-12):
        raise ValueError("Numeric tree export does not match sklearn predictions.")
    return result


def predict_numeric(model: NumericModel, row: FeatureRow) -> float:
    if model.encoder is None:
        raise ValueError("Naive baselines need their as-of context.")
    encoded = transform(model.encoder, (row,))[0]
    if model.spec.kind == "RIDGE":
        return float(model.intercept + encoded @ np.asarray(model.coefficients))
    # sklearn decision-tree traversal consumes float32 input; coefficients remain float64.
    x = encoded.astype(np.float32)
    prediction = model.intercept
    for tree in model.trees:
        node = 0
        while tree.left[node] != -1:
            node = (
                tree.left[node]
                if x[tree.feature[node]] <= tree.threshold[node]
                else tree.right[node]
            )
        prediction += model.spec.learning_rate * tree.value[node]
    return float(prediction)


def predict_example(model: NumericModel, example: TrainingExample) -> float | None:
    if model.encoder is None:
        request = example.context.request
        return baseline_prediction(
            model.spec,
            example.features,
            as_of_day=request.as_of.date().toordinal(),
            month=request.fixing_horizon_start.month,
        )
    value = predict_numeric(model, example.features)
    return value if np.isfinite(value) and value > 0 else None
