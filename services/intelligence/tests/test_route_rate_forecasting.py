"""SYNTHETIC_PIPELINE_VALIDATION_ONLY: forecasting, leakage, governance and runtime tests."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from domain.external_planning import ExecutionMode
from domain.route_rate_forecasting import (
    CandidateSpec,
    FeatureConfig,
    ForecastBlock,
    OptionalFeatureSpec,
    PromotionPolicy,
    PromotionStatus,
    RouteRateForecastRequest,
    RouteRateForecastResult,
    SignalObservation,
)
from forecasting.external_api import api_fixture_catalog, production_forecaster
from forecasting.fixture_ingestion import ingest_fixtures
from forecasting.route_rate.baselines import baseline_prediction
from forecasting.route_rate.calibration import calibrate, calibrated_band, raw_quantiles
from forecasting.route_rate.dataset import (
    build_dataset,
    fixture_group,
    history_at,
    request_in_scope,
)
from forecasting.route_rate.evaluation import Prediction, error_metrics, quantile_metrics
from forecasting.route_rate.features import (
    FeatureUnavailableError,
    build_examples,
    generate_features,
)
from forecasting.route_rate.identity import canonical_bytes, fingerprint
from forecasting.route_rate.models import (
    NumericModel,
    TreeState,
    fit_encoder,
    fit_model,
    predict_example,
    predict_numeric,
    transform,
)
from forecasting.route_rate.promotion import promotion_decision, select_on_validation
from forecasting.route_rate.registry import (
    LoadedRegistry,
    RouteRateArtifact,
    RouteRateRegistry,
    entry_for,
    installed_registry,
    load_registry,
    write_artifact,
)
from forecasting.route_rate.runtime import forecast_route_rate, integrated_readiness
from forecasting.route_rate.source_io import SourceInput, TrainingInput
from forecasting.route_rate.splits import rolling_splits
from forecasting.route_rate.training import train_route_rate
from forecasting.route_rate_readiness import FixtureDataset
from main import app
from scripts.train_route_rate_model import run
from tests.external_planning_samples import SOURCE, fixture_row, route_request
from tests.route_rate_samples import serving_request, synthetic_pipeline_inputs


@pytest.fixture(scope="module")
def inputs() -> Any:
    return synthetic_pipeline_inputs()


@pytest.fixture(scope="module")
def dataset(inputs: Any) -> Any:
    sources, _, config = inputs
    return build_dataset(
        sources, scope=config.scope, as_of=config.as_of, mode=config.mode, purpose=config.purpose
    )


@pytest.fixture(scope="module")
def examples(inputs: Any, dataset: Any) -> Any:
    _, contexts, config = inputs
    rows, _ = build_examples(dataset, contexts, config.features)
    return rows


@pytest.fixture(scope="module")
def outcome(inputs: Any) -> Any:
    sources, contexts, config = inputs
    return train_route_rate(sources, contexts, config)


def loaded(artifact: RouteRateArtifact) -> LoadedRegistry:
    payload = canonical_bytes(artifact)
    return LoadedRegistry(
        registry=RouteRateRegistry(entries=(entry_for(artifact, "test.json", payload),)),
        artifacts=(artifact,),
    )


def test_generator_is_labelled_multisegment_and_deterministic(inputs: Any) -> None:
    sources, contexts, config = inputs
    assert len(sources[0].rows) == 420 and len(contexts) == 420
    assert all(
        r["is_synthetic"] and r["provenance_quality"] == "SYNTHETIC" for r in sources[0].rows
    )
    assert len(config.scope.segments) == 4
    second, second_contexts, second_config = synthetic_pipeline_inputs()
    assert sources == second and contexts == second_contexts and config == second_config


def test_production_builder_consumes_only_phase1_eligible_rows(inputs: Any) -> None:
    sources, _, config = inputs
    result = build_dataset(
        sources,
        scope=config.scope,
        as_of=config.as_of,
        mode=ExecutionMode.OPERATIONAL_DECISION_SUPPORT,
    )
    assert result.fixtures == ()
    assert any(e.reason == "SYNTHETIC_TARGET" and e.count == 420 for e in result.exclusions)
    original = ingest_fixtures(
        sources[0].rows,
        source=sources[0].source,
        as_of=config.as_of,
        mode=ExecutionMode.REFERENCE_DEMO,
    )
    assert original.eligible_count == 0 and original.ineligible_count == 420


@pytest.mark.parametrize(
    "mode", [ExecutionMode.OPERATIONAL_DECISION_SUPPORT, ExecutionMode.RESEARCH_ANALYSIS]
)
def test_test_only_requires_explicit_reference_mode(inputs: Any, mode: ExecutionMode) -> None:
    sources, _, config = inputs
    with pytest.raises(ValueError, match="TEST_ONLY"):
        build_dataset(
            sources, scope=config.scope, as_of=config.as_of, mode=mode, purpose="TEST_ONLY"
        )


def test_dataset_fingerprint_ignores_transport_format_and_orders_rows(
    inputs: Any, dataset: Any
) -> None:
    sources, _, config = inputs
    raw = json.loads(json.dumps(sources[0].rows, indent=4).replace("\n", "\r\n"))
    shuffled = FixtureDataset(sources[0].source, tuple(reversed(raw)))
    again = build_dataset(
        (shuffled,),
        scope=config.scope,
        as_of=config.as_of,
        mode=config.mode,
        purpose=config.purpose,
    )
    assert again.fingerprint == dataset.fingerprint
    raw[50]["freight_rate_usd_per_mt"] += 1
    changed = build_dataset(
        (FixtureDataset(sources[0].source, tuple(raw)),),
        scope=config.scope,
        as_of=config.as_of,
        mode=config.mode,
        purpose=config.purpose,
    )
    assert changed.fingerprint != dataset.fingerprint


def test_builder_explains_rights_and_comparability_exclusions(inputs: Any) -> None:
    sources, _, config = inputs
    first = dict(sources[0].rows[0])
    first["rights_valid_to"] = "2025-01-01T00:00:00Z"
    second = dict(sources[0].rows[1])
    second["gross_or_net"] = "NET"
    third = dict(sources[0].rows[2])
    third["freight_rate_usd_per_mt"] = None
    result = build_dataset(
        (FixtureDataset(sources[0].source, (first, second, third)),),
        scope=config.scope,
        as_of=config.as_of,
        mode=config.mode,
        purpose=config.purpose,
    )
    assert not result.fixtures
    assert {e.reason for e in result.exclusions} >= {
        "RIGHTS_EXPIRED",
        "OUT_OF_SCOPE",
        "MISSING_TARGET",
    }


def test_future_amendment_does_not_change_historical_features(inputs: Any, dataset: Any) -> None:
    sources, contexts, config = inputs
    context = contexts[200]
    old = dict(sources[0].rows[100])
    amendment = {
        **old,
        "revision_id": 1,
        "freight_rate_usd_per_mt": 999,
        "label_available_at": "2026-01-02T00:00:00Z",
    }
    changed_sources = (FixtureDataset(sources[0].source, (*sources[0].rows, amendment)),)
    amended = build_dataset(
        changed_sources,
        scope=config.scope,
        as_of=config.as_of,
        mode=config.mode,
        purpose=config.purpose,
    )
    before = generate_features(
        context.request, history_at(dataset, context.request.as_of), config.features, test_only=True
    )
    after = generate_features(
        context.request, history_at(amended, context.request.as_of), config.features, test_only=True
    )
    assert before.numeric == after.numeric and before.fingerprint == after.fingerprint


def test_future_label_and_target_itself_never_enter_lags(inputs: Any, dataset: Any) -> None:
    _, contexts, config = inputs
    context = contexts[200]
    features = generate_features(context.request, dataset.fixtures, config.features, test_only=True)
    assert all(
        f.label_available_at <= context.request.as_of
        and f.fixture_date < context.request.as_of.date()
        for f in features.history
    )
    assert context.fixture_group_id not in {fixture_group(f) for f in features.history}


def signal(request: RouteRateForecastRequest, **changes: Any) -> SignalObservation:
    if changes.get("kind") == "DISTANCE":
        changes.setdefault("origin_location_id", request.origin_location_id)
        changes.setdefault("destination_location_id", request.destination_location_id)
    return SignalObservation.model_validate(
        {
            "signal_id": "SYNTHETIC-TEST-SIGNAL",
            "kind": "MARKET_INDEX",
            "series": "PI",
            "value": 123,
            "unit": "INDEX_POINTS",
            "observed_at": request.as_of - timedelta(days=2),
            "feature_available_at": request.as_of - timedelta(days=1),
            "valid_to": request.as_of + timedelta(days=10),
            "evidence_reference": "test://synthetic-index-only",
            "vessel_class": "PANAMAX",
            "origin_location_id": None,
            "destination_location_id": None,
            "allowed_uses": ["TRAINING", "RESEARCH", "OPERATIONAL_INFERENCE"],
            "rights_valid_from": "2023-01-01T00:00:00Z",
            "rights_valid_to": "2028-01-01T00:00:00Z",
            "is_synthetic": True,
            **changes,
        }
    )


def test_market_index_is_feature_with_original_units_not_target(inputs: Any, dataset: Any) -> None:
    _, contexts, _ = inputs
    request = contexts[200].request
    features = generate_features(
        request,
        dataset.fixtures,
        FeatureConfig(use_market_index=True),
        (signal(request),),
        test_only=True,
    )
    assert features.numeric[-1] == 123 and features.units[-1] == "INDEX_POINTS"
    assert all(f.freight_rate_usd_per_mt != 123 for f in features.history)


@pytest.mark.parametrize(
    "changes",
    [
        {"feature_available_at": "2027-01-01T00:00:00Z"},
        {"rights_valid_to": "2024-01-01T00:00:00Z"},
        {"series": "CI", "vessel_class": "CAPESIZE"},
        {"allowed_uses": []},
    ],
)
def test_future_wrong_class_or_unlicensed_signals_are_unavailable(
    inputs: Any, dataset: Any, changes: dict[str, Any]
) -> None:
    request = inputs[1][200].request
    with pytest.raises(FeatureUnavailableError, match="MISSING_FEATURE"):
        generate_features(
            request,
            dataset.fixtures,
            FeatureConfig(use_market_index=True, market_index_required=True),
            (signal(request, **changes),),
            test_only=True,
        )


@pytest.mark.parametrize(
    "kind,unit",
    [
        ("BUNKER", "USD_PER_MT"),
        ("COMMODITY", "USD_PER_MT"),
        ("CONGESTION", "DAY"),
        ("VESSEL_AVAILABILITY", "COUNT"),
        ("MACRO", "INDEX_POINTS"),
        ("DISTANCE", "NAUTICAL_MILE"),
    ],
)
def test_optional_adapters_preserve_units_and_missingness(
    inputs: Any, dataset: Any, kind: str, unit: str
) -> None:
    request = inputs[1][200].request
    config = FeatureConfig(
        optional_features=(OptionalFeatureSpec(kind=kind, series="test-series", unit=unit),)
    )
    missing = generate_features(request, dataset.fixtures, config, test_only=True)
    assert missing.numeric[-1] is None and "REDUCED_FEATURE_PATH" in missing.warnings
    supplied = generate_features(
        request,
        dataset.fixtures,
        config,
        (signal(request, kind=kind, series="test-series", unit=unit),),
        test_only=True,
    )
    assert supplied.numeric[-1] == 123 and supplied.units[-1] == unit


def test_future_planning_snapshot_or_vessel_nomination_rejected(inputs: Any, dataset: Any) -> None:
    _, contexts, config = inputs
    context = contexts[200]
    future = context.model_copy(
        update={"feature_available_at": context.request.as_of + timedelta(seconds=1)}
    )
    rows, exclusions = build_examples(dataset, (future,), config.features)
    assert not rows and exclusions == {"FUTURE_FEATURE": 1}
    nominated = context.model_copy(
        update={"request": context.request.model_copy(update={"vessel_class": "CAPESIZE"})}
    )
    rows, exclusions = build_examples(dataset, (nominated,), config.features)
    assert not rows and exclusions == {"INCOMPATIBLE_CONTEXT": 1}


def test_no_future_fuel_or_realized_congestion(inputs: Any, dataset: Any) -> None:
    request = inputs[1][200].request
    for kind in ("BUNKER", "CONGESTION"):
        observation = signal(
            request,
            kind=kind,
            series="future-test",
            unit="TEST_UNIT",
            feature_available_at=request.as_of + timedelta(days=1),
        )
        config = FeatureConfig(
            optional_features=(
                OptionalFeatureSpec(kind=kind, series="future-test", unit="TEST_UNIT"),
            )
        )
        row = generate_features(request, dataset.fixtures, config, (observation,), test_only=True)
        assert row.numeric[-1] is None and "FUTURE_FEATURE" in row.warnings


def test_calendar_splits_are_ordered_grouped_and_embargoed(
    inputs: Any, dataset: Any, examples: Any
) -> None:
    config = inputs[2]
    folds = rolling_splits(examples, dataset, config.splits)
    assert [f.manifest.role for f in folds] == [
        "VALIDATION",
        "VALIDATION",
        "CALIBRATION",
        "FINAL_TEST",
    ]
    for fold in folds:
        m = fold.manifest
        assert not set(m.training_groups) & set(m.evaluation_groups)
        assert m.training_cutoff <= m.evaluation_start - timedelta(days=config.splits.embargo_days)
        assert all(e.fixture.label_available_at <= m.training_cutoff for e in fold.training)
        assert all(e.context.request.as_of >= m.evaluation_start for e in fold.evaluation)
        assert m.dataset_fingerprint == dataset.fingerprint
    assert folds[-1].training == folds[-2].training
    assert not set(folds[-1].manifest.evaluation_groups) & set(folds[-2].manifest.evaluation_groups)
    assert folds == rolling_splits(tuple(reversed(examples)), dataset, config.splits)


def test_sliding_window_and_insufficient_calendar_history(
    inputs: Any, dataset: Any, examples: Any
) -> None:
    config = inputs[2].splits.model_copy(update={"training_window_days": 210})
    folds = rolling_splits(examples, dataset, config)
    assert all((f.manifest.training_cutoff - f.manifest.training_start).days <= 210 for f in folds)
    with pytest.raises(ValueError, match="minimum calendar"):
        rolling_splits(examples, dataset, config.model_copy(update={"minimum_training_days": 1000}))


def test_duplicate_contexts_do_not_multiply_training_examples(inputs: Any, dataset: Any) -> None:
    context = inputs[1][200]
    rows, excluded = build_examples(dataset, (context, context), inputs[2].features)
    assert len(rows) == 1 and excluded == {"DUPLICATE_CONTEXT": 1}


def test_fold_encoder_uses_training_only_and_rejects_unseen_category(examples: Any) -> None:
    train = tuple(e.features for e in examples[:40])
    encoder = fit_encoder(train)
    outlier = replace(train[-1], numeric=(999999.0, *train[-1].numeric[1:]))
    transformed = transform(encoder, (outlier,))
    assert transformed.shape[1] == encoder.width
    assert max(encoder.maximums) < 999999
    with pytest.raises(ValueError, match="unseen categorical"):
        transform(encoder, (replace(train[0], categories=("UNSEEN", *train[0].categories[1:])),))
    with pytest.raises(ValueError, match="MISSING_FEATURE"):
        transform(encoder, (replace(train[0], numeric=(None, *train[0].numeric[1:])),))


def test_absent_optional_columns_use_reduced_fold_model(examples: Any) -> None:
    rows = tuple(
        replace(
            e.features,
            numeric=(*e.features.numeric, None),
            names=(*e.features.names, "optional"),
            units=(*e.features.units, "TEST"),
        )
        for e in examples[:40]
    )
    encoder = fit_encoder(rows)
    assert len(rows[0].numeric) - 1 not in encoder.active_numeric
    assert np.isfinite(transform(encoder, rows)).all()


@pytest.mark.parametrize("kind", ["LAST_FIXTURE", "TRAILING_MEDIAN", "SEASONAL_MEDIAN"])
def test_naive_baselines_have_explicit_unavailability(examples: Any, kind: str) -> None:
    e = examples[-1]
    spec = CandidateSpec(
        candidate_id="test", kind=kind, role="BASELINE", minimum_support=100000, maximum_age_days=1
    )
    assert (
        baseline_prediction(
            spec,
            e.features,
            as_of_day=e.context.request.as_of.date().toordinal(),
            month=e.context.request.fixing_horizon_start.month,
        )
        is None
    )


@pytest.mark.parametrize("kind", ["RIDGE", "GRADIENT_BOOSTING"])
def test_numeric_models_roundtrip_and_determinism(examples: Any, kind: str) -> None:
    spec = CandidateSpec(candidate_id="test", kind=kind, role="CANDIDATE", estimators=10)
    model = fit_model(spec, examples[:80], 22)
    same = fit_model(spec, examples[:80], 22)
    restored = NumericModel.model_validate_json(model.model_dump_json())
    assert model == same == restored
    assert predict_example(model, examples[81]) == predict_example(restored, examples[81])
    assert predict_example(model, examples[81]) > 0


@pytest.mark.parametrize("q", [0.1, 0.5, 0.9])
def test_quantile_models_export_without_pickle(examples: Any, q: float) -> None:
    spec = CandidateSpec(
        candidate_id="test", kind="GRADIENT_BOOSTING", role="CANDIDATE", estimators=10
    )
    model = fit_model(spec, examples[:80], 22, quantile=q)
    assert model.quantile == q and model.target_transform == "NONE_USD_PER_MT"
    assert predict_numeric(model, examples[81].features) > 0


@pytest.mark.parametrize("left,right", [((0,), (0,)), ((2, -1), (1, -1)), ((-1,), (0,))])
def test_corrupt_tree_topology_cannot_be_loaded(
    left: tuple[int, ...], right: tuple[int, ...]
) -> None:
    with pytest.raises(ValidationError):
        TreeState(
            left=left,
            right=right,
            feature=(0,) * len(left),
            threshold=(0.0,) * len(left),
            value=(1.0,) * len(left),
        )


def test_metrics_in_usd_per_mt_and_unknowns_not_zero(examples: Any) -> None:
    e = examples[0]
    actual = e.fixture.freight_rate_usd_per_mt
    result = error_metrics((Prediction(e, actual - 2), Prediction(e, actual + 4)))
    assert result.mae_usd_per_mt == 3
    assert result.rmse_usd_per_mt == pytest.approx(np.sqrt(10))
    assert result.mape_fraction == pytest.approx(3 / actual)
    assert result.sample_count == result.directional_sample_count == 2
    assert error_metrics(()).mae_usd_per_mt is None
    assert quantile_metrics((), ()).coverage_p10_p90 is None
    qm = quantile_metrics((10.0, 20.0), ((8, 10, 12), (18, 20, 22)))
    assert qm.coverage_p10_p90 == 1 and qm.mean_width_usd_per_mt == 4
    assert qm.pinball_p50 == 0 and qm.pinball_p10 == pytest.approx(0.2)


def constant_quantiles(
    examples: Any, values: tuple[float, float, float]
) -> tuple[NumericModel, ...]:
    encoder = fit_encoder(tuple(e.features for e in examples[:80]))
    spec = CandidateSpec(
        candidate_id="test-quantile", kind="GRADIENT_BOOSTING", role="CANDIDATE", estimators=1
    )
    leaf = TreeState(left=(-1,), right=(-1,), feature=(-2,), threshold=(-2,), value=(0,))
    return tuple(
        NumericModel(spec=spec, encoder=encoder, intercept=value, trees=(leaf,), quantile=q)
        for value, q in zip(values, (0.1, 0.5, 0.9), strict=True)
    )


def test_calibration_can_pass_without_normality_or_standard_deviation(examples: Any) -> None:
    selected = tuple(
        replace(e, fixture=e.fixture.model_copy(update={"freight_rate_usd_per_mt": 30.0}))
        for e in examples[:40]
    )
    models = constant_quantiles(examples, (29, 30, 31))
    result = calibrate(models, selected, PromotionPolicy())
    assert result.status == "CALIBRATED" and result.correction_usd_per_mt == 0
    assert calibrated_band(models, selected[0].features, result.correction_usd_per_mt) == (
        29,
        30,
        31,
    )


def test_calibration_rejects_crossing_and_insufficient_support(examples: Any) -> None:
    crossing = constant_quantiles(examples, (31, 30, 29))
    assert raw_quantiles(crossing, examples[0].features) is None
    assert calibrate(crossing, examples[:40], PromotionPolicy()).status == "POINT_ONLY"
    models = constant_quantiles(examples, (29, 30, 31))
    assert calibrate(models, examples[:4], PromotionPolicy()).correction_usd_per_mt is None


def test_complete_pipeline_reports_baseline_winner_without_production_promotion(
    outcome: Any,
) -> None:
    report = outcome.report
    assert report.claims_boundary == "SYNTHETIC_PIPELINE_VALIDATION_ONLY"
    assert report.purpose == "TEST_ONLY" and report.production_approved is False
    assert report.promotion_status == PromotionStatus.BASELINE_WINNER
    assert report.selected_before_final_test == report.strongest_baseline
    assert report.final_test_used_for_tuning is False
    assert all(r.metrics.mae_usd_per_mt is not None for r in report.validation)
    assert len(report.folds) == 4 and outcome.artifact is not None
    assert report.calibration.status == "POINT_ONLY"
    assert report.calibration.reasons == ("PREDECLARED_FINAL_INTERVAL_GATE_FAILED",)


def test_materiality_policy_can_select_baseline_or_candidate(outcome: Any) -> None:
    baseline = next(
        r for r in outcome.report.validation if r.candidate_id == outcome.report.strongest_baseline
    )
    better_metrics = baseline.metrics.model_copy(
        update={"mae_usd_per_mt": 0.1, "rmse_usd_per_mt": 0.2}
    )
    candidate = baseline.model_copy(
        update={
            "candidate_id": "synthetic-policy-test",
            "role": "CANDIDATE",
            "metrics": better_metrics,
        }
    )
    assert (
        select_on_validation((baseline, candidate), PromotionPolicy())[0] == candidate.candidate_id
    )
    sparse = candidate.model_copy(
        update={"segments": (candidate.segments[0].model_copy(update={"status": "SPARSE"}),)}
    )
    assert select_on_validation((baseline, sparse), PromotionPolicy())[0] == baseline.candidate_id


@pytest.mark.parametrize(
    "gate,value",
    [
        ("real_operational_rights", False),
        ("sufficient_training", False),
        ("sufficient_test_groups", False),
        ("artifact_integrity", False),
    ],
)
def test_production_promotion_gates_fail_closed(outcome: Any, gate: str, value: bool) -> None:
    selected = next(
        r
        for r in outcome.report.final_test
        if r.candidate_id == outcome.report.selected_before_final_test
    )
    flags = {
        "real_operational_rights": True,
        "sufficient_training": True,
        "sufficient_test_groups": True,
        "artifact_integrity": True,
        gate: value,
    }
    status, approved, reasons = promotion_decision(
        selected, selected, PromotionPolicy(), purpose="PRODUCTION", **flags
    )
    assert not approved and reasons
    assert status in (
        PromotionStatus.RIGHTS_BLOCKED,
        PromotionStatus.INSUFFICIENT_EVIDENCE,
        PromotionStatus.REJECTED,
    )


def test_synthetic_report_cannot_be_relabelled_champion(outcome: Any) -> None:
    raw = outcome.artifact.model_dump(mode="json")
    raw["report"]["promotion_status"] = "CHAMPION"
    raw["report"]["production_approved"] = True
    with pytest.raises(ValidationError, match="Test artifacts"):
        RouteRateArtifact.model_validate(raw)


def test_safe_registry_roundtrip_raw_and_semantic_identities(outcome: Any, tmp_path: Path) -> None:
    path = write_artifact(outcome.artifact, tmp_path)
    registry = load_registry(path, allow_test_only=True)
    assert registry.artifacts == (outcome.artifact,)
    with pytest.raises(ValueError, match="SYNTHETIC_PRODUCTION_PROHIBITED"):
        load_registry(path)
    entry = registry.registry.entries[0]
    artifact_path = tmp_path / entry.artifact_path
    pretty = outcome.artifact.model_dump_json(indent=2).replace("\n", "\r\n").encode()
    assert (
        fingerprint(RouteRateArtifact.model_validate_json(pretty)) == entry.artifact_semantic_hash
    )
    artifact_path.write_bytes(pretty)
    with pytest.raises(ValueError, match="Raw artifact identity"):
        load_registry(path, allow_test_only=True)
    with pytest.raises(ValueError, match="Output exists"):
        write_artifact(outcome.artifact, tmp_path)


def test_registry_path_traversal_and_dependency_drift_rejected(
    outcome: Any, tmp_path: Path
) -> None:
    path = write_artifact(outcome.artifact, tmp_path)
    raw = json.loads(path.read_bytes())
    raw["entries"][0]["artifact_path"] = "../escape.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="local file"):
        load_registry(path, allow_test_only=True)
    changed = outcome.artifact.model_copy(update={"dependencies": {"numpy": "invalid"}})
    other = write_artifact(changed, tmp_path / "drift")
    with pytest.raises(ValueError, match="DEPENDENCY_MISMATCH"):
        load_registry(other, allow_test_only=True)


def test_isolated_test_runtime_serves_but_normal_runtime_refuses(inputs: Any, outcome: Any) -> None:
    sources, contexts, config = inputs
    request = serving_request(contexts[-4], config)
    registry = loaded(outcome.artifact)
    production = forecast_route_rate(request, registry, sources)
    assert production.point_estimate_usd_per_mt is None
    assert ForecastBlock.SYNTHETIC_PRODUCTION_PROHIBITED in production.blocked_reasons
    test = forecast_route_rate(request, registry, sources, allow_test_only=True)
    assert test.status == "FORECAST" and test.point_estimate_usd_per_mt > 0
    assert test.evidence.claims_boundary == "SYNTHETIC_PIPELINE_VALIDATION_ONLY"
    assert test.p10_usd_per_mt is test.p50_usd_per_mt is test.p90_usd_per_mt is None
    assert test.interval_status == "POINT_ONLY"


@pytest.mark.parametrize(
    "changes",
    [
        {"cargo_quantity_mt": 79000},
        {"vessel_class": "CAPESIZE"},
        {"commodity": "LIMESTONE"},
        {"destination_location_id": "PORT-HALDIA"},
        {"quantity_basis": "DRY_METRIC_TONNE"},
        {"route_definition_version": "other"},
    ],
)
def test_runtime_scope_is_not_silent_extrapolation(
    inputs: Any, outcome: Any, changes: dict[str, Any]
) -> None:
    sources, contexts, config = inputs
    request = RouteRateForecastRequest.model_validate(
        {
            **serving_request(contexts[-4], config).model_dump(),
            **changes,
        }
    )
    result = forecast_route_rate(request, loaded(outcome.artifact), sources, allow_test_only=True)
    assert result.status == "OUT_OF_SCOPE" and result.point_estimate_usd_per_mt is None


def test_runtime_gates_as_of_integrity_rights_and_stale_history(inputs: Any, outcome: Any) -> None:
    sources, contexts, config = inputs
    request = serving_request(contexts[-4], config)
    registry = loaded(outcome.artifact)
    previous = request.model_copy(
        update={
            "as_of": config.as_of - timedelta(days=1),
            "fixing_horizon_start": request.fixing_horizon_start - timedelta(days=1),
            "fixing_horizon_end": request.fixing_horizon_end - timedelta(days=1),
            "shipment_window_start": request.shipment_window_start - timedelta(days=1),
            "shipment_window_end": request.shipment_window_end - timedelta(days=1),
        }
    )
    assert (
        ForecastBlock.AS_OF_BEFORE_APPROVAL
        in forecast_route_rate(previous, registry, sources, allow_test_only=True).blocked_reasons
    )
    broken = registry.model_copy(update={"registry": RouteRateRegistry()})
    assert (
        ForecastBlock.INVALID_ARTIFACT
        in forecast_route_rate(request, broken, sources, allow_test_only=True).blocked_reasons
    )
    stale = forecast_route_rate(request, registry, allow_test_only=True)
    assert stale.point_estimate_usd_per_mt is None
    assert stale.blocked_reasons[0] in (
        ForecastBlock.STALE_HISTORY,
        ForecastBlock.INSUFFICIENT_SUPPORT,
    )
    later_config = config.model_copy(update={"as_of": datetime(2028, 1, 2, tzinfo=UTC)})
    expired = forecast_route_rate(
        serving_request(contexts[-4], later_config), registry, sources, allow_test_only=True
    )
    assert expired.status == "RIGHTS_BLOCKED" and expired.point_estimate_usd_per_mt is None


def test_scope_fixed_date_granularity_and_laycan_boundaries(inputs: Any) -> None:
    _, contexts, config = inputs
    request = serving_request(contexts[-4], config)
    assert request_in_scope(request, config.scope)
    assert not request_in_scope(
        request.model_copy(
            update={"fixing_horizon_end": request.fixing_horizon_end + timedelta(days=1)}
        ),
        config.scope,
    )
    assert not request_in_scope(
        request.model_copy(
            update={"shipment_window_end": request.shipment_window_end + timedelta(days=1)}
        ),
        config.scope,
    )


def test_unavailable_api_and_readiness_remain_honest(inputs: Any, monkeypatch: Any) -> None:
    monkeypatch.delenv("TIDEFORGE_ROUTE_RATE_REGISTRY", raising=False)
    monkeypatch.delenv("TIDEFORGE_ROUTE_RATE_DATASET", raising=False)
    request = serving_request(inputs[1][-4], inputs[2])
    client = TestClient(app)
    response = client.post("/v1/freight/route-rate/forecast", json=request.model_dump(mode="json"))
    assert response.status_code == 200
    body = RouteRateForecastResult.model_validate(response.json())
    assert body.status == "MODEL_REQUIRED" and body.point_estimate_usd_per_mt is None
    assert body.p10_usd_per_mt is body.p90_usd_per_mt is None
    assert body.model_id is None and "TF-RC01" not in response.text
    readiness = integrated_readiness(request, installed_registry())
    assert (
        readiness.model_readiness.ready is False
        and readiness.operational_readiness.status == "UNKNOWN"
    )


def test_api_validates_input_and_has_no_test_capability_field(inputs: Any) -> None:
    payload = serving_request(inputs[1][-4], inputs[2]).model_dump(mode="json")
    payload["allow_test_only"] = True
    response = TestClient(app).post("/v1/freight/route-rate/forecast", json=payload)
    assert response.status_code == 422
    assert TestClient(app).post("/v1/freight/route-rate/forecast", json={}).status_code == 422


def test_installed_registry_corruption_fails_closed(
    tmp_path: Path, monkeypatch: Any, inputs: Any
) -> None:
    path = tmp_path / "corrupt.json"
    path.write_text("{bad json}")
    monkeypatch.setenv("TIDEFORGE_ROUTE_RATE_REGISTRY", str(path))
    registry = installed_registry()
    assert registry.errors and not registry.artifacts
    result = forecast_route_rate(serving_request(inputs[1][-4], inputs[2]), registry)
    assert (
        result.point_estimate_usd_per_mt is None
        and ForecastBlock.INVALID_ARTIFACT in result.blocked_reasons
    )


def test_offline_cli_writes_labelled_report_and_refuses_production_synthetic(
    inputs: Any, tmp_path: Path
) -> None:
    sources, contexts, config = inputs
    data = TrainingInput(
        sources=tuple(SourceInput(source=s.source, rows=s.rows) for s in sources), contexts=contexts
    )
    dataset_path, config_path = tmp_path / "input.json", tmp_path / "config.json"
    dataset_path.write_bytes(canonical_bytes(data))
    production_config = config.model_copy(
        update={"purpose": "PRODUCTION", "mode": ExecutionMode.OPERATIONAL_DECISION_SUPPORT}
    )
    config_path.write_bytes(canonical_bytes(production_config))
    outcome = run(dataset_path, config_path, tmp_path / "result")
    assert outcome.report.production_approved is False and outcome.artifact is None
    assert (tmp_path / "result" / "validation-report.json").is_file()
    assert not (tmp_path / "result" / "registry.json").exists()


def test_final_test_change_cannot_change_pretest_selection(inputs: Any, outcome: Any) -> None:
    sources, contexts, config = inputs
    final_start = outcome.report.folds[-1].evaluation_start.date().isoformat()
    rows = tuple(
        {**r, "freight_rate_usd_per_mt": float(r["freight_rate_usd_per_mt"]) * 2}
        if str(r["fixture_date"]) >= final_start
        else dict(r)
        for r in sources[0].rows
    )
    changed = train_route_rate((FixtureDataset(sources[0].source, rows),), contexts, config)
    assert changed.report.selection_fingerprint == outcome.report.selection_fingerprint
    assert changed.report.validation == outcome.report.validation
    assert changed.report.dataset_fingerprint != outcome.report.dataset_fingerprint
    assert changed.report.final_test != outcome.report.final_test


def test_current_training_rights_also_apply_to_historical_lag_features(inputs: Any) -> None:
    sources, contexts, config = inputs
    expired = tuple({**r, "rights_valid_to": "2025-01-01T00:00:00Z"} for r in sources[0].rows)
    dataset = build_dataset(
        (FixtureDataset(sources[0].source, expired),),
        scope=config.scope,
        as_of=config.as_of,
        mode=config.mode,
        purpose=config.purpose,
    )
    assert not dataset.fixtures
    assert history_at(dataset, contexts[100].request.as_of) == ()


def test_current_source_assertion_can_pass_production_dataset_boundary(inputs: Any) -> None:
    # In-memory synthetic test of a source ASSERTING enterprise provenance, not real data.
    sources, _, config = inputs
    assertions = tuple(
        {**r, "is_synthetic": False, "provenance_quality": "ENTERPRISE"}
        for r in sources[0].rows[:4]
    )
    result = build_dataset(
        (FixtureDataset(sources[0].source, assertions),),
        scope=config.scope,
        as_of=config.as_of,
        mode=ExecutionMode.OPERATIONAL_DECISION_SUPPORT,
    )
    assert len(result.fixtures) == 4 and not result.exclusions
    test_result = build_dataset(
        (FixtureDataset(sources[0].source, assertions),),
        scope=config.scope,
        as_of=config.as_of,
        mode=ExecutionMode.REFERENCE_DEMO,
        purpose="TEST_ONLY",
    )
    assert not test_result.fixtures
    assert test_result.exclusions[0].reason == "TEST_ONLY_REQUIRES_SYNTHETIC"


def test_latest_revision_and_duplicates_do_not_cross_dataset_boundary(inputs: Any) -> None:
    sources, _, config = inputs
    row = dict(sources[0].rows[0])
    newer = {**row, "revision_id": 1, "freight_rate_usd_per_mt": 50.0}
    result = build_dataset(
        (FixtureDataset(sources[0].source, (row, row, newer)),),
        scope=config.scope,
        as_of=config.as_of,
        mode=config.mode,
        purpose=config.purpose,
    )
    assert len(result.fixtures) == 1 and result.fixtures[0].revision_id == 1
    assert {e.reason for e in result.exclusions} >= {"DUPLICATE_FIXTURE", "SUPERSEDED_REVISION"}


def test_scope_requires_valid_order_and_explicit_segments(inputs: Any) -> None:
    raw = inputs[2].scope.model_dump()
    for change in (
        {"minimum_cargo_mt": 80000},
        {"strategy": "SEGMENTED"},
        {"maximum_fixing_horizon_days": 1},
        {"maximum_laycan_lead_days": 1},
        {"segments": [raw["segments"][0], raw["segments"][0]]},
    ):
        with pytest.raises(ValidationError):
            type(inputs[2].scope).model_validate({**raw, **change})


def test_numeric_identity_survives_default_coercion_and_timezone_equivalence() -> None:
    assert fingerprint({"weight": 10}) == fingerprint({"weight": 10.0})
    assert fingerprint({"weight": -0.0}) == fingerprint({"weight": 0})
    first = datetime.fromisoformat("2026-01-01T00:00:00+00:00")
    second = datetime.fromisoformat("2026-01-01T05:30:00+05:30")
    assert fingerprint(first) == fingerprint(second)
    with pytest.raises(ValueError):
        canonical_bytes({"invalid": float("nan")})


def test_materiality_and_segment_degradation_cannot_be_hidden_by_pooled_score(outcome: Any) -> None:
    baseline = next(
        r for r in outcome.report.validation if r.candidate_id == outcome.report.strongest_baseline
    )
    pooled = baseline.metrics.model_copy(update={"mae_usd_per_mt": 0.01, "rmse_usd_per_mt": 0.02})
    damaged = baseline.segments[0].model_copy(
        update={"metrics": baseline.segments[0].metrics.model_copy(update={"mae_usd_per_mt": 100})}
    )
    candidate = baseline.model_copy(
        update={
            "candidate_id": "synthetic-pooled",
            "role": "CANDIDATE",
            "metrics": pooled,
            "segments": (damaged, *baseline.segments[1:]),
        }
    )
    assert (
        select_on_validation((baseline, candidate), PromotionPolicy())[0] == baseline.candidate_id
    )


def test_candidate_that_fails_final_gate_is_rejected_without_retuning(outcome: Any) -> None:
    baseline = next(
        r for r in outcome.report.final_test if r.candidate_id == outcome.report.strongest_baseline
    )
    worse = baseline.model_copy(
        update={
            "candidate_id": "synthetic-final-failure",
            "role": "CANDIDATE",
            "metrics": baseline.metrics.model_copy(update={"mae_usd_per_mt": 1000}),
        }
    )
    status, approved, reasons = promotion_decision(
        worse,
        baseline,
        PromotionPolicy(),
        purpose="TEST_ONLY",
        real_operational_rights=False,
        sufficient_training=True,
        sufficient_test_groups=True,
        artifact_integrity=True,
    )
    assert status == "REJECTED" and not approved
    assert reasons == ("FROZEN_CANDIDATE_FAILED_FINAL_BASELINE_GATE",)


def test_isolated_api_override_serves_test_artifact_without_enabling_normal_runtime(
    inputs: Any, outcome: Any
) -> None:
    sources, contexts, config = inputs
    app.dependency_overrides[installed_registry] = lambda: loaded(outcome.artifact)
    app.dependency_overrides[api_fixture_catalog] = lambda: sources
    app.dependency_overrides[production_forecaster] = lambda: partial(
        forecast_route_rate, allow_test_only=True
    )
    try:
        response = TestClient(app).post(
            "/v1/freight/route-rate/forecast",
            json=serving_request(contexts[-4], config).model_dump(mode="json"),
        )
        assert response.status_code == 200
        assert response.json()["status"] == "FORECAST"
        assert response.json()["rights_status"] == "TEST_ONLY"
        assert (
            response.json()["evidence"]["claims_boundary"] == "SYNTHETIC_PIPELINE_VALIDATION_ONLY"
        )
        app.dependency_overrides.pop(production_forecaster)
        blocked = TestClient(app).post(
            "/v1/freight/route-rate/forecast",
            json=serving_request(contexts[-4], config).model_dump(mode="json"),
        )
        assert blocked.json()["point_estimate_usd_per_mt"] is None
    finally:
        for dependency in (installed_registry, api_fixture_catalog, production_forecaster):
            app.dependency_overrides.pop(dependency, None)


def test_invalid_installed_dataset_has_typed_service_failure(
    inputs: Any, tmp_path: Path, monkeypatch: Any
) -> None:
    path = tmp_path / "bad-data.json"
    path.write_text("{}")
    monkeypatch.setenv("TIDEFORGE_ROUTE_RATE_DATASET", str(path))
    response = TestClient(app).post(
        "/v1/freight/route-rate/forecast",
        json=serving_request(inputs[1][-4], inputs[2]).model_dump(mode="json"),
    )
    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "INVALID_FIXTURE_SOURCE"


def test_required_baselines_cannot_be_removed_to_force_a_candidate(inputs: Any) -> None:
    config = inputs[2]
    raw = config.model_dump()
    raw["candidates"] = [c.model_dump() for c in config.candidates if c.kind != "RIDGE"]
    with pytest.raises(ValidationError, match="All four"):
        type(config).model_validate(raw)


def test_training_count_readiness_does_not_imply_model_ready() -> None:
    # Synthetic unit-test representations of enterprise assertions, never installed market data.
    request = RouteRateForecastRequest.model_validate(route_request().model_dump())
    sources = (
        FixtureDataset(SOURCE, tuple(fixture_row(fixture_id=f"TEST-COUNT-{i}") for i in range(30))),
    )
    result = integrated_readiness(
        request, LoadedRegistry(registry=RouteRateRegistry(), artifacts=()), sources
    )
    assert result.data_readiness.eligible_fixture_count == 30
    assert result.model_readiness.training_possible is True
    assert not result.model_readiness.ready and not result.model_readiness.approved_model_exists


def test_sparse_segment_cannot_inherit_pooled_validation(inputs: Any, outcome: Any) -> None:
    sources, contexts, config = inputs
    artifact = outcome.artifact
    support = tuple(s.model_copy(update={"status": "SPARSE"}) for s in artifact.support)
    sparse = artifact.model_copy(update={"support": support})
    result = forecast_route_rate(
        serving_request(contexts[-4], config), loaded(sparse), sources, allow_test_only=True
    )
    assert result.segment_support_status == "SPARSE"
    assert ForecastBlock.SEGMENT_NOT_VALIDATED in result.blocked_reasons
    assert result.point_estimate_usd_per_mt is None


def test_committed_report_matches_recomputed_synthetic_validation(outcome: Any) -> None:
    from domain.route_rate_forecasting import ValidationReport

    path = Path(__file__).parent / "fixtures/route_rate/synthetic-validation-v1.json"
    report = ValidationReport.model_validate_json(path.read_bytes())
    assert report.claims_boundary == "SYNTHETIC_PIPELINE_VALIDATION_ONLY"
    assert report.purpose == "TEST_ONLY" and not report.production_approved
    assert report.dataset_fingerprint == outcome.report.dataset_fingerprint
    assert report.selected_before_final_test == outcome.report.selected_before_final_test
    assert report.folds == outcome.report.folds
    for recorded, recomputed in zip(report.validation, outcome.report.validation, strict=True):
        assert recorded.metrics.mae_usd_per_mt == pytest.approx(
            recomputed.metrics.mae_usd_per_mt, rel=1e-8
        )
        assert recorded.metrics.rmse_usd_per_mt == pytest.approx(
            recomputed.metrics.rmse_usd_per_mt, rel=1e-8
        )
