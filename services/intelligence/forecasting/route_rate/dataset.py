"""Phase-1-governed datasets; the labelled TEST_ONLY path never changes production eligibility."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from domain.external_planning import ExecutionMode, PlanningReason
from domain.freight_fixtures import HistoricalFreightFixture
from domain.route_rate_forecasting import (
    ExclusionCount,
    ForecastSegment,
    Purpose,
    RouteRateForecastRequest,
    RouteRateScope,
)
from forecasting.fixture_ingestion import compare_rate_basis, fixture_eligibility, ingest_fixtures
from forecasting.route_rate.identity import fingerprint
from forecasting.route_rate_readiness import FixtureDataset


def fixture_group(fixture: HistoricalFreightFixture) -> str:
    return fingerprint([fixture.source_id, fixture.fixture_id])


def segment_for(value: HistoricalFreightFixture | RouteRateForecastRequest) -> ForecastSegment:
    return ForecastSegment(
        origin_location_id=value.origin_location_id,
        destination_location_id=value.destination_location_id,
        route_definition_version=value.route_definition_version,
        vessel_class=value.vessel_class,
        commodity=value.commodity,
    )


def fixture_in_scope(fixture: HistoricalFreightFixture, scope: RouteRateScope) -> bool:
    return (
        segment_for(fixture) in scope.segments
        and compare_rate_basis(fixture, scope.commercial_basis).comparable
        and fixture.quantity_basis == scope.quantity_basis
        and scope.minimum_cargo_mt <= fixture.cargo_quantity_mt <= scope.maximum_cargo_mt
        and scope.training_start <= fixture.fixture_date <= scope.training_end
    )


def request_in_scope(request: RouteRateForecastRequest, scope: RouteRateScope) -> bool:
    return (
        segment_for(request) in scope.segments
        and request.fixing_horizon_start == request.fixing_horizon_end
        and compare_rate_basis(request.commercial_basis, scope.commercial_basis).comparable
        and request.quantity_basis == scope.quantity_basis
        and scope.minimum_cargo_mt <= request.cargo_quantity_mt <= scope.maximum_cargo_mt
        and scope.minimum_fixing_horizon_days
        <= (request.fixing_horizon_start - request.as_of.date()).days
        <= (request.fixing_horizon_end - request.as_of.date()).days
        <= scope.maximum_fixing_horizon_days
        and scope.minimum_laycan_lead_days
        <= (request.shipment_window_start - request.fixing_horizon_end).days
        <= (request.shipment_window_start - request.fixing_horizon_start).days
        <= scope.maximum_laycan_lead_days
        and (request.shipment_window_end - request.shipment_window_start).days
        <= scope.maximum_laycan_width_days
    )


@dataclass(frozen=True)
class RouteRateDataset:
    dataset_id: str
    fingerprint: str
    scope: RouteRateScope
    purpose: Purpose
    mode: ExecutionMode
    as_of: datetime
    fixtures: tuple[HistoricalFreightFixture, ...]
    sources: tuple[FixtureDataset, ...]
    exclusions: tuple[ExclusionCount, ...]


def build_dataset(
    sources: tuple[FixtureDataset, ...],
    *,
    scope: RouteRateScope,
    as_of: datetime,
    mode: ExecutionMode,
    purpose: Purpose = "PRODUCTION",
) -> RouteRateDataset:
    if purpose == "TEST_ONLY" and mode != ExecutionMode.REFERENCE_DEMO:
        raise ValueError("TEST_ONLY requires explicit REFERENCE_DEMO mode.")
    if len({s.source.source_id for s in sources}) != len(sources):
        raise ValueError("Each source revision history must be supplied in one batch.")
    counts: Counter[str] = Counter()
    eligible: list[HistoricalFreightFixture] = []
    retained: list[HistoricalFreightFixture] = []
    for source in sorted(sources, key=lambda s: s.source.source_id):
        report = ingest_fixtures(source.rows, source=source.source, as_of=as_of, mode=mode)
        retained.extend(report.accepted_raw_fixtures)
        for rejected in report.rejected_fixtures:
            counts.update(r.value for r in rejected.reasons)
        rows = list(report.training_eligible_fixtures)
        for excluded in report.training_ineligible_fixtures:
            # Deliberately separate testing lane; Phase 1 still declares these ineligible.
            if purpose == "TEST_ONLY" and excluded.reasons == (PlanningReason.SYNTHETIC_TARGET,):
                rows.append(excluded.fixture)
            else:
                counts.update(r.value for r in excluded.reasons)
        for fixture in rows:
            if purpose == "TEST_ONLY" and not fixture.is_synthetic:
                counts["TEST_ONLY_REQUIRES_SYNTHETIC"] += 1
            elif fixture_in_scope(fixture, scope):
                eligible.append(fixture)
            else:
                counts["OUT_OF_SCOPE"] += 1
    eligible.sort(key=lambda f: (f.fixture_date, fixture_group(f), f.revision_id))
    exclusions = tuple(ExclusionCount(reason=k, count=v) for k, v in sorted(counts.items()))
    # Transport digests and ingestion times remain lineage, not semantic target identity.
    content = [
        f.model_dump(exclude={"raw_sha256", "ingested_at", "evidence_locator"})
        for f in sorted(retained, key=lambda f: (fixture_group(f), f.revision_id))
    ]
    digest = fingerprint(
        {
            "scope": scope,
            "as_of": as_of,
            "purpose": purpose,
            "mode": mode,
            "history": content,
            "eligible": [fixture_group(f) for f in eligible],
            "exclusions": exclusions,
        }
    )
    return RouteRateDataset(
        "route-rate-" + digest[:20],
        digest,
        scope,
        purpose,
        mode,
        as_of,
        tuple(eligible),
        sources,
        exclusions,
    )


def history_at(dataset: RouteRateDataset, as_of: datetime) -> tuple[HistoricalFreightFixture, ...]:
    historical = build_dataset(
        dataset.sources,
        scope=dataset.scope,
        as_of=as_of,
        mode=dataset.mode,
        purpose=dataset.purpose,
    ).fixtures
    allowed_exception = (
        {PlanningReason.SYNTHETIC_TARGET} if dataset.purpose == "TEST_ONLY" else set()
    )
    # Historical availability does not grant permission to train on expired evidence today.
    return tuple(
        f
        for f in historical
        if set(fixture_eligibility(f, as_of=dataset.as_of, mode=dataset.mode)) <= allowed_exception
    )
