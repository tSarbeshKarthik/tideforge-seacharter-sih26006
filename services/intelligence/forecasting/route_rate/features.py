"""Point-in-time features with historical planning snapshots and source availability checks."""

import math
from dataclasses import dataclass
from datetime import datetime
from statistics import mean, median, pstdev

from domain.external_planning import ExecutionMode
from domain.freight_fixtures import HistoricalFreightFixture
from domain.route_rate_forecasting import (
    FeatureConfig,
    ForecastBlock,
    HistoricalPlanningContext,
    RouteRateForecastRequest,
    SignalObservation,
)
from forecasting.fixture_ingestion import compare_rate_basis
from forecasting.route_rate.dataset import (
    RouteRateDataset,
    fixture_group,
    history_at,
    request_in_scope,
    segment_for,
)
from forecasting.route_rate.identity import fingerprint


class FeatureUnavailableError(ValueError):
    def __init__(self, reason: ForecastBlock):
        self.reason = reason
        super().__init__(reason.value)


@dataclass(frozen=True)
class FeatureRow:
    numeric: tuple[float | None, ...]
    names: tuple[str, ...]
    units: tuple[str, ...]
    categories: tuple[str, ...]
    history: tuple[HistoricalFreightFixture, ...]
    fingerprint: str
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class TrainingExample:
    context: HistoricalPlanningContext
    fixture: HistoricalFreightFixture
    features: FeatureRow

    @property
    def group_id(self) -> str:
        return fixture_group(self.fixture)


def comparable_history(
    history: tuple[HistoricalFreightFixture, ...],
    request: RouteRateForecastRequest,
) -> tuple[HistoricalFreightFixture, ...]:
    return tuple(
        sorted(
            (
                f
                for f in history
                if f.label_available_at <= request.as_of
                and f.fixture_date < request.as_of.date()
                and segment_for(f) == segment_for(request)
                and f.quantity_basis == request.quantity_basis
                and compare_rate_basis(f, request.commercial_basis).comparable
            ),
            key=lambda f: (f.fixture_date, f.label_available_at, fixture_group(f)),
        )
    )


def generate_features(
    request: RouteRateForecastRequest,
    history: tuple[HistoricalFreightFixture, ...],
    config: FeatureConfig,
    signals: tuple[SignalObservation, ...] = (),
    *,
    test_only: bool = False,
) -> FeatureRow:
    comparable = comparable_history(history, request)
    recent = tuple(
        f
        for f in comparable
        if (request.as_of.date() - f.fixture_date).days <= config.trailing_days
    )
    if not comparable or len(recent) < config.minimum_history_count:
        raise FeatureUnavailableError(ForecastBlock.INSUFFICIENT_SUPPORT)
    age = (request.as_of.date() - comparable[-1].fixture_date).days
    if age > config.maximum_history_age_days:
        raise FeatureUnavailableError(ForecastBlock.STALE_HISTORY)
    rates = [f.freight_rate_usd_per_mt for f in recent]
    last = comparable[-1].freight_rate_usd_per_mt
    previous = comparable[-2].freight_rate_usd_per_mt if len(comparable) > 1 else None
    day = request.fixing_horizon_start.timetuple().tm_yday
    numeric: list[float | None] = [
        last,
        previous,
        mean(rates),
        median(rates),
        last - previous if previous is not None else None,
        pstdev(rates),
        float(age),
        float(len(recent)),
        request.cargo_quantity_mt,
        float((request.fixing_horizon_start - request.as_of.date()).days),
        float((request.shipment_window_start - request.fixing_horizon_start).days),
        float((request.shipment_window_end - request.shipment_window_start).days),
        float(request.fixing_horizon_start.month),
        float((request.fixing_horizon_start.month - 1) // 3 + 1),
        math.sin(2 * math.pi * day / 365.25),
        math.cos(2 * math.pi * day / 365.25),
    ]
    names = [
        "last_rate",
        "previous_rate",
        "trailing_mean",
        "trailing_median",
        "recent_change",
        "dispersion",
        "history_age",
        "history_count",
        "cargo_quantity",
        "fixing_horizon",
        "laycan_lead",
        "laycan_width",
        "month",
        "quarter",
        "day_sin",
        "day_cos",
    ]
    units = ["USD_PER_MT"] * 6 + [
        "DAY",
        "COUNT",
        request.quantity_basis,
        "DAY",
        "DAY",
        "DAY",
        "MONTH",
        "QUARTER",
        "DIMENSIONLESS",
        "DIMENSIONLESS",
    ]
    requested: list[tuple[str, str, str, bool]] = [
        (s.kind, s.series, s.unit, s.required) for s in config.optional_features
    ]
    if config.use_market_index:
        series = {"HANDYSIZE": "HSI", "SUPRAMAX": "SI", "PANAMAX": "PI", "CAPESIZE": "CI"}[
            request.vessel_class
        ]
        requested.insert(0, ("MARKET_INDEX", series, "INDEX_POINTS", config.market_index_required))
    warnings: set[str] = set()
    used_signals: list[SignalObservation] = []
    for kind, series, unit, required in requested:
        matches = []
        for signal in signals:
            if (signal.kind, signal.series, signal.unit) != (kind, series, unit):
                continue
            if (
                signal.vessel_class not in (None, request.vessel_class)
                or signal.origin_location_id not in (None, request.origin_location_id)
                or signal.destination_location_id not in (None, request.destination_location_id)
            ):
                continue
            if signal.feature_available_at > request.as_of or signal.observed_at > request.as_of:
                warnings.add(ForecastBlock.FUTURE_FEATURE.value)
                continue
            if (
                signal.valid_to <= request.as_of
                or not signal.rights_valid_from <= request.as_of < signal.rights_valid_to
                or "TRAINING" not in signal.allowed_uses
                or (
                    request.mode == ExecutionMode.OPERATIONAL_DECISION_SUPPORT
                    and "OPERATIONAL_INFERENCE" not in signal.allowed_uses
                )
                or (
                    request.mode == ExecutionMode.RESEARCH_ANALYSIS
                    and "RESEARCH" not in signal.allowed_uses
                )
                or (signal.is_synthetic and not test_only)
            ):
                warnings.add("FEATURE_RIGHTS_OR_VALIDITY_BLOCKED")
                continue
            matches.append(signal)
        chosen = (
            max(matches, key=lambda s: (s.observed_at, s.feature_available_at, s.signal_id))
            if matches
            else None
        )
        if chosen is None and required:
            raise FeatureUnavailableError(ForecastBlock.MISSING_FEATURE)
        numeric.append(chosen.value if chosen is not None else None)
        names.append(kind + ":" + series)
        units.append(unit)
        if chosen:
            used_signals.append(chosen)
        else:
            warnings.add("REDUCED_FEATURE_PATH")
    categories = (
        request.origin_location_id,
        request.destination_location_id,
        request.vessel_class.value,
        request.commodity.value,
        request.commercial_basis.contract_type.value,
        request.commercial_basis.rate_basis_id,
    )
    digest = fingerprint(
        {
            "request": request,
            "config": config,
            "values": numeric,
            "units": units,
            "categories": categories,
            "history": [
                (fixture_group(f), f.revision_id, f.label_available_at) for f in comparable
            ],
            "signals": used_signals,
        }
    )
    return FeatureRow(
        tuple(numeric),
        tuple(names),
        tuple(units),
        categories,
        comparable,
        digest,
        tuple(sorted(warnings)),
    )


def build_examples(
    dataset: RouteRateDataset,
    contexts: tuple[HistoricalPlanningContext, ...],
    config: FeatureConfig,
    signals: tuple[SignalObservation, ...] = (),
) -> tuple[tuple[TrainingExample, ...], dict[str, int]]:
    targets = {fixture_group(f): f for f in dataset.fixtures}
    cache: dict[datetime, tuple[HistoricalFreightFixture, ...]] = {}
    examples: list[TrainingExample] = []
    exclusions: dict[str, int] = {}
    seen: set[tuple[str, datetime]] = set()
    for context in sorted(contexts, key=lambda c: (c.request.as_of, c.fixture_group_id)):
        request = context.request
        fixture = targets.get(context.fixture_group_id)
        reason = None
        identity = (context.fixture_group_id, request.as_of)
        if identity in seen:
            reason = "DUPLICATE_CONTEXT"
        seen.add(identity)
        if context.feature_available_at > request.as_of:
            reason = ForecastBlock.FUTURE_FEATURE.value
        elif (
            context.is_synthetic != (dataset.purpose == "TEST_ONLY") or request.mode != dataset.mode
        ):
            reason = ForecastBlock.INCOMPATIBLE_CONTEXT.value
        elif fixture is None:
            reason = "NO_ELIGIBLE_TARGET"
        elif (
            not request_in_scope(request, dataset.scope)
            or segment_for(request) != segment_for(fixture)
            or request.fixing_horizon_start != request.fixing_horizon_end
            or request.fixing_horizon_start != fixture.fixture_date
            or request.cargo_quantity_mt != fixture.cargo_quantity_mt
            or request.shipment_window_start != fixture.laycan_start
            or request.shipment_window_end != fixture.laycan_end
        ):
            reason = ForecastBlock.INCOMPATIBLE_CONTEXT.value
        if reason:
            exclusions[reason] = exclusions.get(reason, 0) + 1
            continue
        assert fixture is not None
        if request.as_of not in cache:
            # Re-resolve revision history at each origin, not at the final dataset date.
            cache[request.as_of] = history_at(dataset, request.as_of)
        history = tuple(
            f for f in cache[request.as_of] if fixture_group(f) != context.fixture_group_id
        )
        try:
            row = generate_features(
                request, history, config, signals, test_only=dataset.purpose == "TEST_ONLY"
            )
            examples.append(TrainingExample(context, fixture, row))
        except FeatureUnavailableError as exc:
            exclusions[exc.reason.value] = exclusions.get(exc.reason.value, 0) + 1
    return tuple(examples), exclusions
