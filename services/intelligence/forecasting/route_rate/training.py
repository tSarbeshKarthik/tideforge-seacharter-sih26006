"""Offline temporal selection, independent calibration, one final gate and immutable artifacts."""

from collections import Counter
from dataclasses import dataclass
from statistics import mean
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from domain.external_planning import ExecutionMode, PlanningModel
from domain.route_rate_forecasting import (
    CalibrationResult,
    CandidateSpec,
    ExclusionCount,
    FeatureConfig,
    HistoricalPlanningContext,
    ModelEvaluation,
    PromotionPolicy,
    PromotionStatus,
    Purpose,
    RouteRateScope,
    SegmentSupport,
    SignalObservation,
    TemporalSplitConfig,
    ValidationReport,
)
from forecasting.fixture_ingestion import fixture_eligibility
from forecasting.route_rate.baselines import default_candidates
from forecasting.route_rate.calibration import calibrate, calibrated_band
from forecasting.route_rate.dataset import build_dataset, history_at, segment_for
from forecasting.route_rate.evaluation import Prediction, evaluate_predictions, quantile_metrics
from forecasting.route_rate.features import TrainingExample, build_examples
from forecasting.route_rate.identity import fingerprint
from forecasting.route_rate.models import NumericModel, fit_model, predict_example
from forecasting.route_rate.promotion import promotion_decision, select_on_validation
from forecasting.route_rate.registry import RouteRateArtifact, dependency_versions
from forecasting.route_rate.splits import TemporalFold, rolling_splits
from forecasting.route_rate_readiness import FixtureDataset


class TrainingConfig(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    scope: RouteRateScope
    mode: ExecutionMode
    purpose: Purpose
    as_of: AwareDatetime
    features: FeatureConfig
    splits: TemporalSplitConfig
    policy: PromotionPolicy
    candidates: tuple[CandidateSpec, ...] = Field(default_factory=default_candidates)
    random_seed: int = Field(ge=0)
    code_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def candidate_identity(self) -> "TrainingConfig":
        if not self.candidates or len({c.candidate_id for c in self.candidates}) != len(
            self.candidates
        ):
            raise ValueError("Candidates must have unique predeclared identities.")
        baseline_kinds = {c.kind for c in self.candidates if c.role == "BASELINE"}
        if not {"LAST_FIXTURE", "TRAILING_MEDIAN", "SEASONAL_MEDIAN", "RIDGE"} <= baseline_kinds:
            raise ValueError("All four predeclared baseline families are required.")
        if any(
            c.role == "CANDIDATE" and c.kind not in ("RIDGE", "GRADIENT_BOOSTING")
            for c in self.candidates
        ):
            raise ValueError("Supervised candidate family is unsupported.")
        if self.purpose == "TEST_ONLY" and self.mode != ExecutionMode.REFERENCE_DEMO:
            raise ValueError("TEST_ONLY requires REFERENCE_DEMO.")
        return self


@dataclass(frozen=True)
class TrainingOutcome:
    report: ValidationReport
    artifact: RouteRateArtifact | None


def _predictions(
    model: NumericModel, examples: tuple[TrainingExample, ...]
) -> tuple[Prediction, ...]:
    predictions = []
    for example in examples:
        try:
            value = predict_example(model, example)
        except ValueError:
            value = None
        predictions.append(Prediction(example, value))
    return tuple(predictions)


def _empty_calibration() -> CalibrationResult:
    return CalibrationResult(
        status="NOT_CALIBRATED",
        correction_usd_per_mt=None,
        sample_count=0,
        metrics=quantile_metrics((), ()),
        reasons=("NO_EVALUATED_MODEL",),
    )


def _support(
    scope: RouteRateScope, training: tuple[TrainingExample, ...], evaluation: ModelEvaluation
) -> tuple[SegmentSupport, ...]:
    output = []
    for segment in scope.segments:
        samples = [e for e in training if segment_for(e.fixture) == segment]
        result = next(s for s in evaluation.segments if s.segment_key == segment.key())
        cargo = [e.fixture.cargo_quantity_mt for e in samples]
        horizon = [
            (e.context.request.fixing_horizon_start - e.context.request.as_of.date()).days
            for e in samples
        ]
        lead = [(e.fixture.laycan_start - e.fixture.fixture_date).days for e in samples]
        width = [(e.fixture.laycan_end - e.fixture.laycan_start).days for e in samples]
        output.append(
            SegmentSupport(
                segment_key=segment.key(),
                status=result.status,
                training_count=result.training_count,
                test_count=result.unique_fixture_count,
                minimum_cargo_mt=min(cargo) if cargo else None,
                maximum_cargo_mt=max(cargo) if cargo else None,
                minimum_fixing_horizon_days=min(horizon) if horizon else None,
                maximum_fixing_horizon_days=max(horizon) if horizon else None,
                minimum_laycan_lead_days=min(lead) if lead else None,
                maximum_laycan_lead_days=max(lead) if lead else None,
                maximum_laycan_width_days=max(width) if width else None,
            )
        )
    return tuple(output)


def train_route_rate(
    sources: tuple[FixtureDataset, ...],
    contexts: tuple[HistoricalPlanningContext, ...],
    config: TrainingConfig,
    signals: tuple[SignalObservation, ...] = (),
) -> TrainingOutcome:
    dataset = build_dataset(
        sources, scope=config.scope, as_of=config.as_of, mode=config.mode, purpose=config.purpose
    )
    usable_signals = tuple(
        s
        for s in signals
        if s.rights_valid_from <= config.as_of < s.rights_valid_to
        and "TRAINING" in s.allowed_uses
        and (
            config.mode != ExecutionMode.OPERATIONAL_DECISION_SUPPORT
            or "OPERATIONAL_INFERENCE" in s.allowed_uses
        )
        and (config.mode != ExecutionMode.RESEARCH_ANALYSIS or "RESEARCH" in s.allowed_uses)
        and (config.purpose == "TEST_ONLY" or not s.is_synthetic)
    )
    examples, feature_exclusions = build_examples(
        dataset, contexts, config.features, usable_signals
    )
    counts = Counter({e.reason: e.count for e in dataset.exclusions})
    counts.update(feature_exclusions)
    if len(usable_signals) != len(signals):
        counts["FEATURE_TRAINING_RIGHTS_BLOCKED"] += len(signals) - len(usable_signals)
    folds: tuple[TemporalFold, ...] = ()
    try:
        folds = rolling_splits(examples, dataset, config.splits)
    except ValueError:
        counts["INSUFFICIENT_CALENDAR_WINDOW"] += 1
    validation_results = []
    for spec in config.candidates:
        predictions: list[Prediction] = []
        all_train: list[TrainingExample] = []
        for fold in folds:
            if fold.manifest.role != "VALIDATION":
                continue
            all_train.extend(fold.training)
            if (
                len({e.group_id for e in fold.training})
                < config.scope.minimum_training_observations
            ):
                predictions.extend(Prediction(e, None) for e in fold.evaluation)
                continue
            model = fit_model(spec, fold.training, config.random_seed)
            predictions.extend(_predictions(model, fold.evaluation))
        validation_results.append(
            evaluate_predictions(spec, tuple(predictions), tuple(all_train), config.scope)
        )
    validation = tuple(validation_results)
    selected_id, baseline_id = select_on_validation(validation, config.policy)
    selection_hash = fingerprint(
        {
            "selected": selected_id,
            "baseline": baseline_id,
            "validation": validation,
            "policy": config.policy,
            "candidates": config.candidates,
            "features": config.features,
            "scope": config.scope,
            "seed": config.random_seed,
        }
    )
    base_report = {
        "claims_boundary": "SYNTHETIC_PIPELINE_VALIDATION_ONLY"
        if config.purpose == "TEST_ONLY"
        else "GOVERNED_FIXTURE_EVALUATION",
        "purpose": config.purpose,
        "dataset_id": dataset.dataset_id,
        "dataset_fingerprint": dataset.fingerprint,
        "scope": config.scope,
        "feature_config": config.features,
        "split_config": config.splits,
        "policy": config.policy,
        "candidates": config.candidates,
        "folds": tuple(f.manifest for f in folds),
        "validation": validation,
        "selected_before_final_test": selected_id,
        "strongest_baseline": baseline_id,
        "selection_fingerprint": selection_hash,
        "random_seed": config.random_seed,
        "exclusions": tuple(ExclusionCount(reason=k, count=v) for k, v in sorted(counts.items())),
    }
    if selected_id is None or not folds:
        report = ValidationReport.model_validate(
            {
                **base_report,
                "final_test": (),
                "calibration": _empty_calibration(),
                "final_quantile_metrics": quantile_metrics((), ()),
                "promotion_status": PromotionStatus.INSUFFICIENT_EVIDENCE,
                "production_approved": False,
                "promotion_reasons": ("NO_ELIGIBLE_BASELINE_OR_SUFFICIENT_TEMPORAL_EVIDENCE",),
            }
        )
        return TrainingOutcome(report, None)
    calibration_fold = next(f for f in folds if f.manifest.role == "CALIBRATION")
    final_fold = next(f for f in folds if f.manifest.role == "FINAL_TEST")
    training = calibration_fold.training
    frozen_specs = tuple(
        c for c in config.candidates if c.candidate_id == selected_id or c.role == "BASELINE"
    )
    models = {c.candidate_id: fit_model(c, training, config.random_seed) for c in frozen_specs}
    # Quantile hyperparameters are fixed before calibration and final test are opened.
    quantile_spec = CandidateSpec(
        candidate_id="quantile-bundle", kind="GRADIENT_BOOSTING", role="CANDIDATE"
    )
    quantile_models = tuple(
        fit_model(quantile_spec, training, config.random_seed, quantile=q) for q in (0.1, 0.5, 0.9)
    )
    calibration = calibrate(quantile_models, calibration_fold.evaluation, config.policy)
    final_results = tuple(
        evaluate_predictions(
            c, _predictions(models[c.candidate_id], final_fold.evaluation), training, config.scope
        )
        for c in frozen_specs
    )
    bands = tuple(
        calibrated_band(quantile_models, e.features, calibration.correction_usd_per_mt)
        for e in final_fold.evaluation
    )
    actual = tuple(e.fixture.freight_rate_usd_per_mt for e in final_fold.evaluation)
    final_quantiles = quantile_metrics(actual, bands)
    segment_quantiles = {}
    intervals_acceptable = (
        calibration.status == "CALIBRATED" and bool(actual) and all(b is not None for b in bands)
    )
    for segment in config.scope.segments:
        selected = [
            (e, b)
            for e, b in zip(final_fold.evaluation, bands, strict=True)
            if segment_for(e.fixture) == segment
        ]
        metrics = quantile_metrics(
            tuple(e.fixture.freight_rate_usd_per_mt for e, _ in selected),
            tuple(b for _, b in selected),
        )
        segment_quantiles[segment.key()] = metrics
        if (
            len({e.group_id for e, _ in selected})
            < config.policy.minimum_interval_segment_observations
            or metrics.coverage_p10_p90 is None
            or metrics.coverage_p10_p90 < config.policy.minimum_interval_coverage
            or metrics.mean_width_usd_per_mt is None
            or metrics.mean_width_usd_per_mt
            > mean(e.fixture.freight_rate_usd_per_mt for e, _ in selected)
            * config.policy.maximum_interval_width_fraction
        ):
            intervals_acceptable = False
    if calibration.status == "CALIBRATED" and not intervals_acceptable:
        calibration = calibration.model_copy(
            update={
                "status": "POINT_ONLY",
                "correction_usd_per_mt": None,
                "reasons": ("PREDECLARED_FINAL_INTERVAL_GATE_FAILED",),
            }
        )
    final_results = tuple(
        r.model_copy(
            update={
                "segments": tuple(
                    s.model_copy(update={"quantile_metrics": segment_quantiles[s.segment_key]})
                    for s in r.segments
                )
            }
        )
        if r.candidate_id == selected_id
        else r
        for r in final_results
    )
    selected_result = next(r for r in final_results if r.candidate_id == selected_id)
    eligible_final_baselines = [
        r
        for r in final_results
        if r.role == "BASELINE" and r.complete and r.metrics.mae_usd_per_mt is not None
    ]
    strongest_final = (
        min(eligible_final_baselines, key=lambda r: (r.metrics.mae_usd_per_mt, r.candidate_id))
        if eligible_final_baselines
        else None
    )
    history = history_at(dataset, calibration_fold.manifest.training_cutoff)
    training_signals = tuple(
        s
        for s in usable_signals
        if s.feature_available_at <= calibration_fold.manifest.training_cutoff
    )
    operational_rights = (
        config.mode == ExecutionMode.OPERATIONAL_DECISION_SUPPORT
        and bool(history)
        and all(
            not fixture_eligibility(
                f, as_of=config.as_of, mode=ExecutionMode.OPERATIONAL_DECISION_SUPPORT
            )
            for f in history
        )
        and all(
            not s.is_synthetic
            and "TRAINING" in s.allowed_uses
            and "OPERATIONAL_INFERENCE" in s.allowed_uses
            and s.rights_valid_from <= config.as_of < s.rights_valid_to
            for s in training_signals
        )
    )
    status, approved, reasons = promotion_decision(
        selected_result,
        strongest_final,
        config.policy,
        purpose=config.purpose,
        real_operational_rights=operational_rights,
        sufficient_training=len({e.group_id for e in training})
        >= config.scope.minimum_training_observations,
        sufficient_test_groups=len({e.group_id for e in final_fold.evaluation})
        >= config.policy.minimum_test_observations,
        artifact_integrity=True,
    )
    report = ValidationReport.model_validate(
        {
            **base_report,
            "final_test": final_results,
            "calibration": calibration,
            "final_quantile_metrics": final_quantiles,
            "promotion_status": status,
            "production_approved": approved,
            "promotion_reasons": reasons,
        }
    )
    model_id = ("TEST_ONLY-" if config.purpose == "TEST_ONLY" else "route-rate-") + fingerprint(
        {"dataset": dataset.fingerprint, "selection": selection_hash, "report": report}
    )[:20]
    artifact = RouteRateArtifact(
        purpose=config.purpose,
        model_id=model_id,
        scope=config.scope,
        feature_config=config.features,
        dataset_id=dataset.dataset_id,
        dataset_fingerprint=dataset.fingerprint,
        training_cutoff=calibration_fold.manifest.training_cutoff,
        created_at=config.as_of,
        training_mode=config.mode,
        model=models[selected_id],
        quantile_models=quantile_models,
        history=history,
        training_signals=training_signals,
        support=_support(config.scope, training, selected_result),
        report=report,
        dependencies=dependency_versions(),
        code_version=config.code_version,
    )
    return TrainingOutcome(report, artifact)
