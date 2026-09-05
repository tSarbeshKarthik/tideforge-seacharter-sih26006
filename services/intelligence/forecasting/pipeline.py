"""End-to-end, chronology-safe freight forecasting experiment runner."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from domain.freight_forecasting import FreightDatasetManifest
from domain.ml_forecasting import (
    FreightModelEvaluationArtifact,
    TargetDataRights,
    TargetFormulation,
    TargetUseStatus,
)
from forecasting.baselines import baseline_predictions
from forecasting.evaluation import (
    FinalTestGuard,
    make_chronological_plan,
    probabilistic_metrics,
    promotion_status,
    regression_metrics,
    repair_quantile_crossing,
)
from forecasting.features import (
    DryBulkCrossIndexPoint,
    FeatureVariant,
    FreightSeriesPoint,
    SupervisedExample,
    build_supervised_examples,
    feature_set_version,
)
from forecasting.governance import TargetAuthorizationAssessment, assess_target_authorization
from forecasting.models import (
    GradientBoostingForecastModel,
    GradientBoostingQuantileBundle,
)
from forecasting.source_ingestion import ExternalSeriesObservation


class TargetDataBlockedError(ValueError):
    """Training was refused by provenance, rights, or target-availability policy."""


@dataclass(frozen=True)
class ExperimentConfiguration:
    horizon_observations: int = 14
    minimum_train_size: int = 120
    validation_size: int = 28
    final_test_size: int = 56
    walk_forward_step: int = 28
    boost_round_candidates: tuple[int, ...] = (40, 80)
    random_seed: int = 26006


@dataclass(frozen=True)
class CompletedExperiment:
    evaluation: FreightModelEvaluationArtifact
    selected_boost_rounds: int
    point_model: GradientBoostingForecastModel
    quantile_model: GradientBoostingQuantileBundle


@dataclass(frozen=True)
class DevelopmentCandidate:
    formulation: TargetFormulation
    feature_variant: FeatureVariant
    boost_rounds: int
    validation_mae: float
    validation_observations: int


@dataclass(frozen=True)
class FrozenDevelopmentConfiguration:
    formulation: TargetFormulation
    feature_variant: FeatureVariant
    boost_rounds: int
    validation_mae: float
    candidates: tuple[DevelopmentCandidate, ...]


def _xy(
    examples: tuple[SupervisedExample, ...], start: int, end: int
) -> tuple[tuple[tuple[float, ...], ...], tuple[float, ...]]:
    selected = examples[start:end]
    return (
        tuple(item.feature_values for item in selected),
        tuple(item.target for item in selected),
    )


def _development_score(
    examples: tuple[SupervisedExample, ...],
    config: ExperimentConfiguration,
    rounds: int,
) -> tuple[float, int]:
    plan = make_chronological_plan(
        len(examples),
        horizon_observations=config.horizon_observations,
        minimum_train_size=config.minimum_train_size,
        validation_size=config.validation_size,
        final_test_size=config.final_test_size,
        step_size=config.walk_forward_step,
    )
    feature_names = examples[0].feature_names
    actual: list[float] = []
    predicted: list[float] = []
    for fold in plan.folds:
        train_x, train_y = _xy(examples, fold.train_start, fold.train_end)
        validation_x, validation_y = _xy(examples, fold.validation_start, fold.validation_end)
        model = GradientBoostingForecastModel(
            random_seed=config.random_seed,
            n_estimators=rounds,
        ).fit(train_x, train_y, feature_names)
        actual.extend(validation_y)
        predicted.extend(model.predict(validation_x))
    metrics = regression_metrics(tuple(actual), tuple(predicted))
    return metrics.mae, metrics.observations


def _examples_for_variant(
    points: tuple[FreightSeriesPoint, ...],
    formulation: TargetFormulation,
    variant: FeatureVariant,
    config: ExperimentConfiguration,
    external_observations: tuple[ExternalSeriesObservation, ...],
    cross_index_points: tuple[DryBulkCrossIndexPoint, ...],
) -> tuple[SupervisedExample, ...]:
    return build_supervised_examples(
        points,
        horizon_observations=config.horizon_observations,
        formulation=formulation,
        external_observations=(
            external_observations if variant == FeatureVariant.EXTERNAL_MACRO else ()
        ),
        cross_index_points=(
            cross_index_points if variant != FeatureVariant.PI_HISTORY_ONLY else ()
        ),
        feature_variant=variant,
    )


def select_development_configuration(
    *,
    points: tuple[FreightSeriesPoint, ...],
    formulation: TargetFormulation,
    external_observations: tuple[ExternalSeriesObservation, ...],
    cross_index_points: tuple[DryBulkCrossIndexPoint, ...],
    config: ExperimentConfiguration | None = None,
) -> FrozenDevelopmentConfiguration:
    """Choose only from walk-forward development folds; the final test is unread."""
    config = config or ExperimentConfiguration()
    candidates: list[DevelopmentCandidate] = []
    for variant in FeatureVariant:
        examples = _examples_for_variant(
            points,
            formulation,
            variant,
            config,
            external_observations,
            cross_index_points,
        )
        if not examples:
            raise ValueError(f"Feature construction produced no examples for {variant.value}.")
        for rounds in config.boost_round_candidates:
            mae, count = _development_score(examples, config, rounds)
            candidates.append(
                DevelopmentCandidate(formulation, variant, rounds, mae, count)
            )
    winner = min(
        candidates,
        key=lambda item: (item.validation_mae, item.feature_variant.value, item.boost_rounds),
    )
    return FrozenDevelopmentConfiguration(
        formulation=formulation,
        feature_variant=winner.feature_variant,
        boost_rounds=winner.boost_rounds,
        validation_mae=winner.validation_mae,
        candidates=tuple(candidates),
    )


def _select_boost_rounds(
    examples: tuple[SupervisedExample, ...], config: ExperimentConfiguration
) -> int:
    scores = [
        (_development_score(examples, config, rounds)[0], rounds)
        for rounds in config.boost_round_candidates
    ]
    return min(scores)[1]


def _evaluate_frozen(
    *,
    examples: tuple[SupervisedExample, ...],
    selected_rounds: int,
    feature_variant: FeatureVariant,
    manifest: FreightDatasetManifest,
    authorization: TargetAuthorizationAssessment,
    created_at: datetime,
    config: ExperimentConfiguration,
) -> CompletedExperiment:
    feature_names = examples[0].feature_names
    if any(item.feature_names != feature_names for item in examples):
        raise ValueError("Point-in-time feature schema is not stable across observations.")
    plan = make_chronological_plan(
        len(examples),
        horizon_observations=config.horizon_observations,
        minimum_train_size=config.minimum_train_size,
        validation_size=config.validation_size,
        final_test_size=config.final_test_size,
        step_size=config.walk_forward_step,
    )
    train_x, train_y = _xy(examples, 0, plan.final_fit_end)
    test_x, test_y = _xy(examples, plan.final_test_start, plan.final_test_end)
    point_model = GradientBoostingForecastModel(
        random_seed=config.random_seed,
        n_estimators=selected_rounds,
    ).fit(train_x, train_y, feature_names)
    point_predictions = point_model.predict(test_x)
    quantile_model = GradientBoostingQuantileBundle(
        random_seed=config.random_seed,
        n_estimators=selected_rounds,
    ).fit(train_x, train_y, feature_names)
    quantile_predictions = tuple(
        (ordered[0], ordered[1], ordered[2], ordered[3], ordered[4])
        for ordered in (
            repair_quantile_crossing(row) for row in quantile_model.predict(test_x)
        )
    )

    baseline_values: dict[str, list[float]] = {}
    for example in examples[plan.final_test_start : plan.final_test_end]:
        for name, value in baseline_predictions(example, config.horizon_observations).items():
            baseline_values.setdefault(name, []).append(value)
    baseline_metrics = {
        name: regression_metrics(test_y, tuple(values))
        for name, values in baseline_values.items()
    }
    model_metrics = regression_metrics(test_y, point_predictions)
    status, strongest, relative_change = promotion_status(model_metrics, baseline_metrics)
    first = examples[0]
    validation_start = examples[plan.folds[0].validation_start]
    validation_end = examples[plan.folds[-1].validation_end - 1]
    test_start = examples[plan.final_test_start]
    test_end = examples[plan.final_test_end - 1]
    evaluation = FreightModelEvaluationArtifact(
        evaluation_id=(
            f"{manifest.dataset_id}-{examples[0].formulation.value}-"
            f"{feature_variant.value}-h{config.horizon_observations}"
        ),
        created_at=created_at,
        dataset_id=manifest.dataset_id,
        dataset_version=manifest.dataset_version,
        data_sha256=manifest.content_sha256,
        target_series_id="PI",
        target_formulation=examples[0].formulation,
        horizon_observations=config.horizon_observations,
        train_start=first.prediction_date,
        train_end=examples[plan.folds[0].train_end - 1].target_date,
        validation_start=validation_start.prediction_date,
        validation_end=validation_end.target_date,
        test_start=test_start.prediction_date,
        test_end=test_end.target_date,
        model_id="gradient-boosting",
        model_version=f"sklearn-gbr-pit-v2-estimators-{selected_rounds}",
        feature_set_version=feature_set_version(feature_variant),
        random_seed=config.random_seed,
        baseline_metrics=baseline_metrics,
        model_metrics=model_metrics,
        probabilistic_metrics=probabilistic_metrics(test_y, quantile_predictions),
        strongest_baseline=strongest,
        relative_mae_change=relative_change,
        promotion_status=status,
        target_use_status=authorization.status,
        provenance_limitations=authorization.reasons,
        final_training_cutoff=examples[plan.final_fit_end - 1].target_date,
    )
    return CompletedExperiment(
        evaluation=evaluation,
        selected_boost_rounds=selected_rounds,
        point_model=point_model,
        quantile_model=quantile_model,
    )


def run_final_experiment(
    *,
    points: tuple[FreightSeriesPoint, ...],
    formulation: TargetFormulation,
    external_observations: tuple[ExternalSeriesObservation, ...],
    manifest: FreightDatasetManifest,
    rights: TargetDataRights | None,
    raw_target_payload: bytes,
    created_at: datetime,
    final_test_guard: FinalTestGuard,
    config: ExperimentConfiguration | None = None,
    cross_index_points: tuple[DryBulkCrossIndexPoint, ...] = (),
    feature_variant: FeatureVariant = FeatureVariant.PI_HISTORY_ONLY,
) -> CompletedExperiment:
    """Select on walk-forward validation, then consume the final test exactly once."""
    config = config or ExperimentConfiguration()
    authorization = assess_target_authorization(manifest, rights, raw_target_payload)
    if authorization.status == TargetUseStatus.BLOCKED:
        raise TargetDataBlockedError(
            "Freight target is not authorized: " + ", ".join(authorization.reasons)
        )
    examples = _examples_for_variant(
        points,
        formulation,
        feature_variant,
        config,
        external_observations,
        cross_index_points,
    )
    if not examples:
        raise ValueError("Feature construction produced no supervised observations.")
    selected_rounds = _select_boost_rounds(examples, config)

    # Selection is frozen above. No final-test values have been read by _select_boost_rounds.
    final_test_guard.consume()
    return _evaluate_frozen(
        examples=examples,
        selected_rounds=selected_rounds,
        feature_variant=feature_variant,
        manifest=manifest,
        authorization=authorization,
        created_at=created_at,
        config=config,
    )


def run_frozen_final_experiments(
    *,
    points: tuple[FreightSeriesPoint, ...],
    frozen_configurations: tuple[FrozenDevelopmentConfiguration, ...],
    external_observations: tuple[ExternalSeriesObservation, ...],
    cross_index_points: tuple[DryBulkCrossIndexPoint, ...],
    manifest: FreightDatasetManifest,
    rights: TargetDataRights | None,
    raw_target_payload: bytes,
    created_at: datetime,
    final_test_guard: FinalTestGuard,
    config: ExperimentConfiguration | None = None,
) -> tuple[CompletedExperiment, ...]:
    """Evaluate pre-frozen formulations after one shared final-test access event."""
    config = config or ExperimentConfiguration()
    if not frozen_configurations:
        raise ValueError("At least one frozen development configuration is required.")
    authorization = assess_target_authorization(manifest, rights, raw_target_payload)
    if authorization.status == TargetUseStatus.BLOCKED:
        raise TargetDataBlockedError(
            "Freight target is not authorized: " + ", ".join(authorization.reasons)
        )
    prepared: list[tuple[FrozenDevelopmentConfiguration, tuple[SupervisedExample, ...]]] = []
    holdout_dates: tuple[date, date] | None = None
    for frozen in frozen_configurations:
        examples = _examples_for_variant(
            points,
            frozen.formulation,
            frozen.feature_variant,
            config,
            external_observations,
            cross_index_points,
        )
        plan = make_chronological_plan(
            len(examples),
            horizon_observations=config.horizon_observations,
            minimum_train_size=config.minimum_train_size,
            validation_size=config.validation_size,
            final_test_size=config.final_test_size,
            step_size=config.walk_forward_step,
        )
        candidate_dates = (
            examples[plan.final_test_start].prediction_date,
            examples[plan.final_test_end - 1].target_date,
        )
        if holdout_dates is not None and candidate_dates != holdout_dates:
            raise ValueError("Frozen configurations do not share the same final holdout.")
        holdout_dates = candidate_dates
        prepared.append((frozen, examples))
    final_test_guard.consume()
    return tuple(
        _evaluate_frozen(
            examples=examples,
            selected_rounds=frozen.boost_rounds,
            feature_variant=frozen.feature_variant,
            manifest=manifest,
            authorization=authorization,
            created_at=created_at,
            config=config,
        )
        for frozen, examples in prepared
    )
