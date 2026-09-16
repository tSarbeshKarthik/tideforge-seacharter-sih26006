"""Fail-closed approved model/baseline serving. Test capability is never an HTTP request field."""

import math
from collections import defaultdict
from datetime import datetime
from typing import Literal

from domain.external_planning import (
    ExecutionMode,
    ReadinessCheck,
    ReadinessStatus,
    RouteRateModelReadiness,
)
from domain.freight_fixtures import FixtureSource, HistoricalFreightFixture
from domain.procurement import ProcurementReadinessResponse
from domain.route_rate import RouteRateReadinessResponse
from domain.route_rate_forecasting import (
    ForecastBlock,
    ForecastEvidence,
    PromotionStatus,
    RouteRateForecastRequest,
    RouteRateForecastResult,
    SignalObservation,
)
from forecasting.fixture_ingestion import fixture_eligibility
from forecasting.route_rate.baselines import baseline_prediction
from forecasting.route_rate.calibration import calibrated_band
from forecasting.route_rate.dataset import (
    build_dataset,
    fixture_group,
    request_in_scope,
    segment_for,
)
from forecasting.route_rate.features import FeatureUnavailableError, generate_features
from forecasting.route_rate.identity import fingerprint
from forecasting.route_rate.models import predict_numeric
from forecasting.route_rate.registry import LoadedRegistry, RouteRateArtifact, dependency_versions
from forecasting.route_rate_readiness import FixtureDataset, assess_route_rate_readiness


def artifact_sources(artifact: RouteRateArtifact) -> tuple[FixtureDataset, ...]:
    grouped: dict[str, list[HistoricalFreightFixture]] = defaultdict(list)
    for fixture in artifact.history:
        grouped[fixture.source_id].append(fixture)
    sources = []
    for source_id, rows in sorted(grouped.items()):
        first = rows[0]
        source = FixtureSource(
            source_id=source_id,
            source_version=first.source_version,
            raw_sha256=first.raw_sha256,
            evidence_locator=first.evidence_locator,
        )
        sources.append(FixtureDataset(source, tuple(f.model_dump(mode="json") for f in rows)))
    return tuple(sources)


def rights_cleared(artifact: RouteRateArtifact, as_of: datetime, *, test_only: bool) -> bool:
    if test_only:
        return artifact.purpose == "TEST_ONLY" and all(
            set(fixture_eligibility(f, as_of=as_of, mode=ExecutionMode.REFERENCE_DEMO))
            == {"SYNTHETIC_TARGET"}
            for f in artifact.history
        )
    return (
        bool(artifact.history)
        and all(
            not fixture_eligibility(f, as_of=as_of, mode=ExecutionMode.OPERATIONAL_DECISION_SUPPORT)
            for f in artifact.history
        )
        and all(
            not s.is_synthetic
            and "OPERATIONAL_INFERENCE" in s.allowed_uses
            and "TRAINING" in s.allowed_uses
            and s.rights_valid_from <= as_of < s.rights_valid_to
            for s in artifact.training_signals
        )
    )


def _unavailable(
    request: RouteRateForecastRequest,
    reason: ForecastBlock,
    *,
    status: Literal[
        "MODEL_REQUIRED", "UNAVAILABLE", "OUT_OF_SCOPE", "RIGHTS_BLOCKED"
    ] = "UNAVAILABLE",
) -> RouteRateForecastResult:
    return RouteRateForecastResult(
        status=status,
        forecast_id="rr-" + fingerprint([request, reason])[:24],
        request=request,
        interval_reason=reason.value,
        segment_support_status="OUT_OF_DOMAIN"
        if reason == ForecastBlock.OUT_OF_SCOPE
        else "NOT_VALIDATED",
        observation_support=0,
        ood_warnings=(reason.value,)
        if reason
        in (
            ForecastBlock.OUT_OF_SCOPE,
            ForecastBlock.STALE_HISTORY,
            ForecastBlock.INSUFFICIENT_SUPPORT,
        )
        else (),
        rights_status="BLOCKED" if reason == ForecastBlock.RIGHTS_BLOCKED else "UNKNOWN",
        blocked_reasons=(reason,),
    )


def _segment_in_domain(artifact: RouteRateArtifact, request: RouteRateForecastRequest) -> bool:
    support = next(
        (s for s in artifact.support if s.segment_key == segment_for(request).key()), None
    )
    if support is None or support.status != "SUPPORTED":
        return False
    bounds = (
        (support.minimum_cargo_mt, request.cargo_quantity_mt, support.maximum_cargo_mt),
        (
            support.minimum_fixing_horizon_days,
            (request.fixing_horizon_start - request.as_of.date()).days,
            support.maximum_fixing_horizon_days,
        ),
        (
            support.minimum_laycan_lead_days,
            (request.shipment_window_start - request.fixing_horizon_start).days,
            support.maximum_laycan_lead_days,
        ),
    )
    return all(
        low is not None and high is not None and low <= value <= high for low, value, high in bounds
    ) and (
        support.maximum_laycan_width_days is not None
        and (request.shipment_window_end - request.shipment_window_start).days
        <= support.maximum_laycan_width_days
    )


def forecast_route_rate(
    request: RouteRateForecastRequest,
    registry: LoadedRegistry,
    sources: tuple[FixtureDataset, ...] = (),
    signals: tuple[SignalObservation, ...] = (),
    *,
    allow_test_only: bool = False,
) -> RouteRateForecastResult:
    # Phase 1 remains the evidence boundary; it never makes a model ready by itself.
    assess_route_rate_readiness(request, sources)
    if registry.errors:
        return _unavailable(request, ForecastBlock.INVALID_ARTIFACT)
    if not registry.artifacts:
        return _unavailable(request, ForecastBlock.MODEL_REQUIRED, status="MODEL_REQUIRED")
    eligible = [a for a in registry.artifacts if request_in_scope(request, a.scope)]
    if not eligible:
        return _unavailable(request, ForecastBlock.OUT_OF_SCOPE, status="OUT_OF_SCOPE")
    # Deterministic explicit segmented preference, then most recently approved in-scope artifact.
    eligible.sort(
        key=lambda a: (a.scope.strategy == "SEGMENTED", a.created_at, a.model_id), reverse=True
    )
    blocked = _unavailable(request, ForecastBlock.MODEL_REQUIRED, status="MODEL_REQUIRED")
    for artifact in eligible:
        test = (
            allow_test_only
            and artifact.purpose == "TEST_ONLY"
            and request.mode == ExecutionMode.REFERENCE_DEMO
        )
        if artifact.purpose == "TEST_ONLY" and not test:
            blocked = _unavailable(request, ForecastBlock.SYNTHETIC_PRODUCTION_PROHIBITED)
            continue
        if not (
            artifact.report.production_approved or test
        ) or artifact.report.promotion_status not in (
            PromotionStatus.CHAMPION,
            PromotionStatus.BASELINE_WINNER,
            PromotionStatus.CANDIDATE_WINNER,
        ):
            continue
        entry = next(
            (e for e in registry.registry.entries if e.model_id == artifact.model_id), None
        )
        if (
            entry is None
            or fingerprint(artifact) != entry.artifact_semantic_hash
            or fingerprint(artifact.report) != entry.evaluation_fingerprint
        ):
            blocked = _unavailable(request, ForecastBlock.INVALID_ARTIFACT)
            continue
        if artifact.dependencies != dependency_versions():
            blocked = _unavailable(request, ForecastBlock.DEPENDENCY_MISMATCH)
            continue
        if request.as_of < artifact.created_at or request.as_of < artifact.training_cutoff:
            blocked = _unavailable(request, ForecastBlock.AS_OF_BEFORE_APPROVAL)
            continue
        if not rights_cleared(artifact, request.as_of, test_only=test):
            blocked = _unavailable(request, ForecastBlock.RIGHTS_BLOCKED, status="RIGHTS_BLOCKED")
            continue
        if not _segment_in_domain(artifact, request):
            support = next(
                (s for s in artifact.support if s.segment_key == segment_for(request).key()), None
            )
            if support is not None and support.status in ("SPARSE", "NOT_VALIDATED"):
                blocked = _unavailable(request, ForecastBlock.SEGMENT_NOT_VALIDATED).model_copy(
                    update={"segment_support_status": support.status}
                )
            else:
                blocked = _unavailable(request, ForecastBlock.OUT_OF_SCOPE, status="OUT_OF_SCOPE")
            continue
        history_sources = sources or artifact_sources(artifact)
        scope = artifact.scope.model_copy(update={"training_end": request.as_of.date()})
        dataset = build_dataset(
            history_sources,
            scope=scope,
            as_of=request.as_of,
            mode=ExecutionMode.REFERENCE_DEMO
            if test
            else ExecutionMode.OPERATIONAL_DECISION_SUPPORT,
            purpose="TEST_ONLY" if test else "PRODUCTION",
        )
        try:
            features = generate_features(
                request, dataset.fixtures, artifact.feature_config, signals, test_only=test
            )
            if artifact.model.encoder is None:
                point = baseline_prediction(
                    artifact.model.spec,
                    features,
                    as_of_day=request.as_of.date().toordinal(),
                    month=request.fixing_horizon_start.month,
                )
            else:
                point = predict_numeric(artifact.model, features)
            if point is None or not math.isfinite(point) or point <= 0:
                blocked = _unavailable(request, ForecastBlock.INVALID_PREDICTION)
                continue
            bands = calibrated_band(
                artifact.quantile_models,
                features,
                artifact.report.calibration.correction_usd_per_mt,
            )
        except FeatureUnavailableError as exc:
            blocked = _unavailable(request, exc.reason)
            continue
        except ValueError:
            blocked = _unavailable(request, ForecastBlock.OUT_OF_SCOPE, status="OUT_OF_SCOPE")
            continue
        return RouteRateForecastResult(
            status="FORECAST",
            forecast_id="rr-"
            + fingerprint([request, entry.artifact_semantic_hash, features.fingerprint])[:24],
            request=request,
            point_estimate_usd_per_mt=point,
            point_estimator="MEDIAN"
            if artifact.model.spec.kind in ("TRAILING_MEDIAN", "SEASONAL_MEDIAN")
            else "MEAN",
            p10_usd_per_mt=bands[0] if bands else None,
            p50_usd_per_mt=bands[1] if bands else None,
            p90_usd_per_mt=bands[2] if bands else None,
            interval_status="CALIBRATED" if bands else "POINT_ONLY",
            interval_reason="Held-out temporal calibration passed; nominal central 80% interval."
            if bands
            else "Intervals unavailable: calibration gate failed or request quantiles invalid.",
            model_id=artifact.model_id,
            model_version=artifact.model_version,
            dataset_id=artifact.dataset_id,
            training_cutoff=artifact.training_cutoff,
            feature_set_version=artifact.feature_config.version,
            segment_support_status="SUPPORTED",
            observation_support=len(features.history),
            ood_warnings=tuple(
                sorted(set(features.warnings) | set(_feature_warnings(artifact, features.numeric)))
            ),
            rights_status="TEST_ONLY" if test else "CLEARED",
            blocked_reasons=(),
            evidence=ForecastEvidence(
                dataset_fingerprint=artifact.dataset_fingerprint,
                artifact_semantic_hash=entry.artifact_semantic_hash,
                evaluation_fingerprint=entry.evaluation_fingerprint,
                feature_fingerprint=features.fingerprint,
                history_fixture_groups=tuple(fixture_group(f) for f in features.history),
                claims_boundary=artifact.report.claims_boundary,
            ),
        )
    return blocked


def _feature_warnings(
    artifact: RouteRateArtifact, values: tuple[float | None, ...]
) -> tuple[str, ...]:
    encoder = artifact.model.encoder
    if encoder is None:
        return ()
    warnings = []
    for j, i in enumerate(encoder.active_numeric):
        value = values[i]
        if value is not None and not encoder.minimums[j] <= value <= encoder.maximums[j]:
            warnings.append("FEATURE_OUTSIDE_TRAINING_RANGE:" + encoder.names[i])
    for i, value in enumerate(values):
        if i not in encoder.active_numeric and value is not None:
            warnings.append("UNUSED_REDUCED_FEATURE:" + encoder.names[i])
    return tuple(warnings)


def integrated_readiness(
    request: RouteRateForecastRequest,
    registry: LoadedRegistry,
    sources: tuple[FixtureDataset, ...] = (),
    signals: tuple[SignalObservation, ...] = (),
) -> RouteRateReadinessResponse:
    matching = [
        a
        for a in registry.artifacts
        if request_in_scope(request, a.scope) and a.purpose == "PRODUCTION"
    ]
    evaluated = bool(matching)
    approved = any(a.report.production_approved for a in matching)
    evidence_sources = sources or (artifact_sources(matching[0]) if matching else ())
    assessment = assess_route_rate_readiness(request, evidence_sources)
    result = forecast_route_rate(request, registry, sources, signals) if approved else None
    ready = result is not None and result.status == "FORECAST"
    minimum = min((a.scope.minimum_training_observations for a in matching), default=30)
    training_possible = (
        assessment.data_readiness.status == "READY"
        and assessment.data_readiness.eligible_fixture_count >= minimum
    )
    model_state = RouteRateModelReadiness(
        status="READY" if ready else "EVALUATED" if evaluated else "NOT_READY",
        ready=ready,
        model_id=result.model_id if ready and result is not None else None,
        reason="Approved route-rate model/baseline is ready for this scope."
        if ready
        else "Evaluated route-rate evidence exists; serving gates remain blocked."
        if evaluated
        else "No approved route-specific USD/MT forecasting model is installed.",
        training_possible=training_possible,
        evaluated_model_exists=evaluated,
        approved_model_exists=approved,
    )
    return assessment.model_copy(update={"model_readiness": model_state})


def integrate_procurement_models(
    assessment: ProcurementReadinessResponse,
    registry: LoadedRegistry,
    sources: tuple[FixtureDataset, ...],
    signals: tuple[SignalObservation, ...],
) -> ProcurementReadinessResponse:
    routes = tuple(
        integrated_readiness(
            RouteRateForecastRequest.model_validate(r.request.model_dump()),
            registry,
            sources,
            signals,
        )
        for r in assessment.route_rate_assessments
    )
    if not routes:
        return assessment
    states = tuple(r.model_readiness for r in routes)
    ready = all(s.ready for s in states)
    evaluated = any(s.evaluated_model_exists for s in states)
    model = (
        states[0]
        if len(states) == 1
        else RouteRateModelReadiness(
            status="READY" if ready else "EVALUATED" if evaluated else "NOT_READY",
            ready=ready,
            reason="All requested vessel classes have approved forecasts."
            if ready
            else "One or more requested vessel classes lack approved forecasting support.",
            training_possible=all(s.training_possible for s in states),
            evaluated_model_exists=evaluated,
            approved_model_exists=any(s.approved_model_exists for s in states),
        )
    )
    data = ReadinessCheck(
        status=ReadinessStatus.READY
        if all(r.data_readiness.status == "READY" for r in routes)
        else ReadinessStatus.DATA_REQUIRED,
        reasons=tuple(
            sorted({reason for r in routes for reason in r.data_readiness.blocked_reasons})
        ),
        detail="Independent data readiness across requested classes; no allocation inferred.",
    )
    return assessment.model_copy(
        update={
            "route_rate_assessments": routes,
            "route_rate_model": model,
            "route_rate_data": data,
        }
    )
