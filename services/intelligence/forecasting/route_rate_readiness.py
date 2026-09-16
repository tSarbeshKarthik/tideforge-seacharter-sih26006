"""Evidence readiness only. No rate model, pooling conversion, or operational clearance."""

from collections.abc import Mapping
from dataclasses import dataclass

from domain.external_planning import (
    PlanningReason as R,
)
from domain.external_planning import (
    ReadinessCheck,
    RouteRateModelReadiness,
)
from domain.external_planning import (
    ReadinessStatus as S,
)
from domain.freight_fixtures import FixtureSource
from domain.route_rate import (
    RouteRateDataReadiness,
    RouteRateReadinessRequest,
    RouteRateReadinessResponse,
)
from forecasting.fixture_ingestion import commercial_reasons, compare_rate_basis, ingest_fixtures
from forecasting.location_scope import route_is_resolved


@dataclass(frozen=True)
class FixtureDataset:
    """Administrator-installed source assertions, never caller-submitted API evidence.

    A source batch must contain its complete revision history at a single manifest
    version. Separate source identities are not assumed independent market samples.
    """

    source: FixtureSource
    rows: tuple[Mapping[str, object], ...]


def installed_fixture_catalog() -> tuple[FixtureDataset, ...]:
    from forecasting.route_rate.source_io import installed_inputs

    inputs = installed_inputs()
    return tuple(FixtureDataset(s.source, s.rows) for s in inputs.sources) if inputs else ()


def assess_route_rate_readiness(
    request: RouteRateReadinessRequest,
    datasets: tuple[FixtureDataset, ...] = (),
) -> RouteRateReadinessResponse:
    if len({d.source.source_id for d in datasets}) != len(datasets):
        raise ValueError("CONFLICTING_REVISION: combine each source history into one manifest.")
    reports = [
        ingest_fixtures(
            d.rows,
            source=d.source,
            as_of=request.as_of,
            mode=request.mode,
        )
        for d in sorted(datasets, key=lambda d: d.source.source_id)
    ]
    all_fixtures = [f for report in reports for f in report.accepted_raw_fixtures]

    def on_route(origin: str, destination: str, version: str) -> bool:
        return (origin, destination, version) == (
            request.origin_location_id,
            request.destination_location_id,
            request.route_definition_version,
        )

    route = [
        f
        for f in all_fixtures
        if on_route(
            f.origin_location_id,
            f.destination_location_id,
            f.route_definition_version,
        )
    ]
    vessel = [f for f in route if f.vessel_class == request.vessel_class]
    commodity = [f for f in vessel if f.commodity == request.commodity]
    comparable = [
        f
        for f in commodity
        if f.quantity_basis == request.quantity_basis
        and compare_rate_basis(f, request.commercial_basis).comparable
    ]
    eligible_keys = {
        (f.source_id, f.fixture_id, f.revision_id)
        for report in reports
        for f in report.training_eligible_fixtures
    }
    eligible = [
        f for f in comparable if (f.source_id, f.fixture_id, f.revision_id) in eligible_keys
    ]
    scoped_ineligible = [
        item
        for report in reports
        for item in report.training_ineligible_fixtures
        if item.fixture in comparable
    ]
    reasons = set(commercial_reasons(request.commercial_basis))
    if not route_is_resolved(request.origin_location_id, request.destination_location_id):
        reasons.add(R.ROUTE_IDENTITY_UNRESOLVED)
    for supported, code in (
        (bool(route), R.UNSUPPORTED_ROUTE),
        (bool(vessel), R.UNSUPPORTED_VESSEL_CLASS),
        (bool(commodity), R.UNSUPPORTED_COMMODITY),
        (bool(comparable), R.INCOMPATIBLE_COMMERCIAL_BASIS),
    ):
        if not supported:
            reasons.add(code)
    quantity_support = bool(eligible) and (
        min(f.cargo_quantity_mt for f in eligible)
        <= request.cargo_quantity_mt
        <= max(f.cargo_quantity_mt for f in eligible)
    )
    if not eligible:
        reasons.add(R.NO_ELIGIBLE_FIXTURES)
        reasons.update(r for item in scoped_ineligible for r in item.reasons)
    elif not quantity_support:
        reasons.add(R.QUANTITY_OUTSIDE_OBSERVED_SUPPORT)
    rights_codes = {
        R.RIGHTS_UNAVAILABLE,
        R.RIGHTS_EXPIRED,
        R.TRAINING_USE_PROHIBITED,
        R.OPERATIONAL_USE_PROHIBITED,
    }
    rights_failures = tuple(
        sorted({r for item in scoped_ineligible for r in item.reasons if r in rights_codes})
    )
    rights = ReadinessCheck(
        status=S.READY if eligible else S.BLOCKED if rights_failures else S.UNKNOWN,
        reasons=() if eligible else rights_failures or (R.RIGHTS_UNAVAILABLE,),
        detail="Rights are checked at request as_of for the eligible comparable subset only.",
    )
    dates = sorted(f.fixture_date for f in eligible)
    return RouteRateReadinessResponse(
        request=request,
        data_readiness=RouteRateDataReadiness(
            status=S.READY if not reasons else S.DATA_REQUIRED,
            eligible_fixture_count=len(eligible),
            rejected_fixture_count=sum(r.rejected_count for r in reports),
            ineligible_fixture_count=len(scoped_ineligible),
            earliest_fixture=dates[0] if dates else None,
            latest_fixture=dates[-1] if dates else None,
            temporal_coverage_days=(dates[-1] - dates[0]).days if dates else None,
            route_support=bool(route),
            vessel_class_support=bool(vessel),
            commodity_support=bool(commodity),
            rate_basis_support=bool(comparable),
            quantity_support=quantity_support,
            rights_status=rights,
            comparability_status=ReadinessCheck(
                status=S.READY if comparable else S.DATA_REQUIRED,
                reasons=() if comparable else (R.INCOMPATIBLE_COMMERCIAL_BASIS,),
                detail="Exact route version, quantity basis and commercial scope; no conversions.",
            ),
            blocked_reasons=tuple(sorted(reasons)),
            source_checksums=tuple(report.source_checksum for report in reports),
        ),
        model_readiness=RouteRateModelReadiness(),
        operational_readiness=ReadinessCheck(
            status=S.UNKNOWN,
            reasons=(R.CLEARANCE_NOT_ASSESSED,),
            detail="Fixture data does not assess vessel, port, berth or terminal clearance.",
        ),
    )
