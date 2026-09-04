"""Phase C1 freight observation, route, forecast, and chronology contract tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from domain.enums import Currency, ProvenanceQuality, VesselSizeClass
from domain.freight_forecasting import (
    DatasetVersionReference,
    EvaluationMode,
    ExternalExplanatoryFeature,
    ForecastHorizon,
    FreightForecastBatch,
    FreightForecastDistribution,
    FreightForecastRequest,
    FreightLocationReference,
    FreightMarketObservation,
    FreightMeasureType,
    FreightRoute,
    FreightUnit,
    LocationType,
    RouteDefinitionType,
    TimeSeriesSplitContract,
    TimeSeriesWindow,
    TrainingWindowMetadata,
)
from domain.provenance import SYNTHETIC_PROVENANCE, Provenance

NOW = datetime(2026, 9, 4, 12, tzinfo=UTC)
ROUTE_ID = "TF-ROUTE-QLD-PARADIP-COKING-COAL"


def authoritative_provenance() -> Provenance:
    return Provenance(
        source_name="Authorized test source",
        publisher="Test publisher",
        retrieved_at=NOW,
        license_class="Test-only",
        quality_class=ProvenanceQuality.ENTERPRISE,
        is_synthetic=False,
    )


def route() -> FreightRoute:
    return FreightRoute(
        route_id=ROUTE_ID,
        name="Queensland to Paradip test route",
        definition_type=RouteDefinitionType.INTERNAL_REFERENCE,
        origin=FreightLocationReference(
            location_id="REGION-QUEENSLAND",
            name="Queensland",
            location_type=LocationType.REGION,
            country_iso2="AU",
        ),
        destination=FreightLocationReference(
            location_id="PORT-PARADIP",
            name="Paradip",
            location_type=LocationType.PORT,
            country_iso2="IN",
        ),
        notes="Internal synthetic test route; not a commercial benchmark.",
    )


def observation(
    *,
    measure: FreightMeasureType = FreightMeasureType.VOYAGE_RATE_USD_PER_TONNE,
    unit: FreightUnit = FreightUnit.USD_PER_METRIC_TONNE,
    currency: Currency | None = Currency.USD,
    value: float = 10.0,
    observed_at: datetime = NOW - timedelta(days=10),
    synthetic: bool = False,
) -> FreightMarketObservation:
    return FreightMarketObservation(
        observed_at=observed_at,
        observation_date=observed_at.date(),
        measure_type=measure,
        value=value,
        unit=unit,
        currency=currency,
        route_id=ROUTE_ID,
        vessel_class=VesselSizeClass.CAPESIZE,
        provenance=SYNTHETIC_PROVENANCE if synthetic else authoritative_provenance(),
        is_synthetic=synthetic,
        notes="Synthetic test value." if synthetic else "Contract test value.",
    )


@pytest.mark.parametrize(
    ("measure", "unit", "currency"),
    [
        (
            FreightMeasureType.VOYAGE_RATE_USD_PER_TONNE,
            FreightUnit.USD_PER_METRIC_TONNE,
            Currency.USD,
        ),
        (
            FreightMeasureType.FIXTURE_RATE_USD_PER_TONNE,
            FreightUnit.USD_PER_METRIC_TONNE,
            Currency.USD,
        ),
        (
            FreightMeasureType.TIMECHARTER_USD_PER_DAY,
            FreightUnit.USD_PER_DAY,
            Currency.USD,
        ),
        (FreightMeasureType.MARKET_INDEX, FreightUnit.INDEX_POINTS, None),
    ],
)
def test_each_freight_measure_accepts_only_its_explicit_unit_and_currency(
    measure: FreightMeasureType,
    unit: FreightUnit,
    currency: Currency | None,
) -> None:
    assert observation(measure=measure, unit=unit, currency=currency).measure_type == measure


@pytest.mark.parametrize(
    ("measure", "unit", "currency"),
    [
        (
            FreightMeasureType.TIMECHARTER_USD_PER_DAY,
            FreightUnit.USD_PER_METRIC_TONNE,
            Currency.USD,
        ),
        (FreightMeasureType.MARKET_INDEX, FreightUnit.INDEX_POINTS, Currency.USD),
        (FreightMeasureType.MARKET_INDEX, FreightUnit.USD_PER_DAY, None),
    ],
)
def test_incompatible_freight_measures_are_never_implicitly_converted(
    measure: FreightMeasureType,
    unit: FreightUnit,
    currency: Currency | None,
) -> None:
    with pytest.raises(ValidationError, match="never converted implicitly"):
        observation(measure=measure, unit=unit, currency=currency)


@pytest.mark.parametrize("value", [-1.0, 0.0, float("inf"), float("nan"), "12.5"])
def test_impossible_or_non_numeric_observation_values_are_rejected(value: object) -> None:
    with pytest.raises(ValidationError):
        observation(value=value)  # type: ignore[arg-type]


def test_synthetic_observation_cannot_masquerade_as_real() -> None:
    payload = observation(synthetic=True).model_dump()
    payload["is_synthetic"] = False
    with pytest.raises(ValidationError, match="synthetic flag"):
        FreightMarketObservation.model_validate(payload)


def test_internal_route_cannot_masquerade_as_commercial_benchmark() -> None:
    with pytest.raises(ValidationError, match="must not masquerade"):
        route().model_copy(
            update={"is_commercial_benchmark": True, "benchmark_provider": "Fake"}
        ).__class__.model_validate(
            {
                **route().model_dump(),
                "is_commercial_benchmark": True,
                "benchmark_provider": "Fake",
            }
        )


def test_route_rejects_identical_origin_and_destination() -> None:
    payload = route().model_dump()
    payload["destination"] = payload["origin"]
    with pytest.raises(ValidationError, match="must differ"):
        FreightRoute.model_validate(payload)


def dataset_reference() -> DatasetVersionReference:
    return DatasetVersionReference(
        dataset_id="SYNTHETIC-TEST-DATASET",
        dataset_version="1.0.0",
        content_sha256="a" * 64,
    )


def forecast_request(
    item: FreightMarketObservation,
    **updates: object,
) -> FreightForecastRequest:
    payload: dict[str, object] = {
        "target_measure": item.measure_type,
        "target_unit": item.unit,
        "target_currency": item.currency,
        "route": route(),
        "vessel_class": VesselSizeClass.CAPESIZE,
        "as_of": NOW,
        "horizon": ForecastHorizon(target_timestamps=(NOW + timedelta(days=7),)),
        "historical_observations": (item,),
        "dataset_versions": (dataset_reference(),),
        "feature_set_version": "features-v1",
        "allow_synthetic_data": item.is_synthetic,
    }
    payload.update(updates)
    return FreightForecastRequest(**payload)  # type: ignore[arg-type]


def test_synthetic_history_requires_explicit_forecast_opt_in() -> None:
    item = observation(synthetic=True)
    with pytest.raises(ValidationError, match="explicit opt-in"):
        forecast_request(item, allow_synthetic_data=False)


def test_mixed_real_and_synthetic_history_requires_separate_opt_in() -> None:
    synthetic = observation(synthetic=True)
    real = observation(value=11.0)
    with pytest.raises(ValidationError, match="Mixed real and synthetic"):
        forecast_request(
            synthetic,
            historical_observations=(synthetic, real),
            allow_synthetic_data=True,
        )


def test_forecast_request_enforces_route_vessel_applicability_and_unique_lineage() -> None:
    item = observation()
    restricted_route = route().model_copy(
        update={"vessel_classes": (VesselSizeClass.PANAMAX,)}
    )
    with pytest.raises(ValidationError, match="not applicable"):
        forecast_request(item, route=restricted_route)
    reference = dataset_reference()
    with pytest.raises(ValidationError, match="references must be unique"):
        forecast_request(item, dataset_versions=(reference, reference))


def test_future_observation_and_unavailable_feature_are_leakage() -> None:
    with pytest.raises(ValidationError, match="available by forecast as-of"):
        forecast_request(observation(observed_at=NOW + timedelta(hours=1)))
    feature = ExternalExplanatoryFeature(
        feature_id="feature-test",
        value=1.0,
        observed_at=NOW - timedelta(days=1),
        available_at=NOW + timedelta(hours=1),
        source_version="v1",
        provenance=authoritative_provenance(),
    )
    with pytest.raises(ValidationError, match="leak future data"):
        forecast_request(observation(), external_features=(feature,))


def distribution(**updates: object) -> FreightForecastDistribution:
    payload: dict[str, object] = {
        "generated_at": NOW,
        "as_of": NOW,
        "target_timestamp": NOW + timedelta(days=7),
        "target_measure": FreightMeasureType.VOYAGE_RATE_USD_PER_TONNE,
        "unit": FreightUnit.USD_PER_METRIC_TONNE,
        "currency": Currency.USD,
        "route_id": ROUTE_ID,
        "vessel_class": VesselSizeClass.CAPESIZE,
        "p10": 8.0,
        "p25": 9.0,
        "p50": 10.0,
        "p75": 11.0,
        "p90": 12.0,
        "model_id": "synthetic-contract-test-model",
        "model_version": "not-trained-test-only",
        "feature_set_version": "features-v1",
        "dataset_versions": (dataset_reference(),),
        "training_window": TrainingWindowMetadata(
            start=NOW - timedelta(days=100),
            end=NOW - timedelta(days=1),
            training_cutoff=NOW,
        ),
    }
    payload.update(updates)
    return FreightForecastDistribution(**payload)  # type: ignore[arg-type]


def test_forecast_percentiles_must_be_ordered_and_positive() -> None:
    with pytest.raises(ValidationError, match="p10 <= p25"):
        distribution(p25=13.0)
    with pytest.raises(ValidationError):
        distribution(p10=-1.0)


def test_forecast_batch_must_match_requested_horizon_exactly() -> None:
    item = distribution()
    batch = FreightForecastBatch(
        requested_target_timestamps=(item.target_timestamp,), distributions=(item,)
    )
    assert batch.distributions == (item,)
    with pytest.raises(ValidationError, match="correspond exactly"):
        FreightForecastBatch(
            requested_target_timestamps=(NOW + timedelta(days=8),),
            distributions=(item,),
        )


def test_forecast_batch_rejects_duplicate_or_non_chronological_targets() -> None:
    first = distribution()
    second = distribution(target_timestamp=NOW + timedelta(days=8))
    with pytest.raises(ValidationError, match="unique and chronological"):
        FreightForecastBatch(
            requested_target_timestamps=(second.target_timestamp, first.target_timestamp),
            distributions=(second, first),
        )


def window(start_day: int, end_day: int) -> TimeSeriesWindow:
    base = datetime(2025, 1, 1, tzinfo=UTC)
    return TimeSeriesWindow(
        start=base + timedelta(days=start_day),
        end=base + timedelta(days=end_day),
    )


def test_time_series_split_is_chronological_and_random_split_is_impossible() -> None:
    contract = TimeSeriesSplitContract(
        evaluation_mode=EvaluationMode.CHRONOLOGICAL_HOLDOUT,
        train=window(0, 29),
        validation=window(30, 39),
        test=window(40, 49),
    )
    assert contract.random_split is False
    with pytest.raises(ValidationError):
        TimeSeriesSplitContract(
            evaluation_mode=EvaluationMode.CHRONOLOGICAL_HOLDOUT,
            train=window(0, 29),
            validation=window(30, 39),
            test=window(40, 49),
            random_split=True,
        )


def test_time_series_split_rejects_overlap_and_requires_walk_forward_step() -> None:
    with pytest.raises(ValidationError, match="Training must end"):
        TimeSeriesSplitContract(
            evaluation_mode=EvaluationMode.CHRONOLOGICAL_HOLDOUT,
            train=window(0, 30),
            validation=window(30, 39),
            test=window(40, 49),
        )
    with pytest.raises(ValidationError, match="requires a positive step"):
        TimeSeriesSplitContract(
            evaluation_mode=EvaluationMode.ROLLING_WALK_FORWARD,
            train=window(0, 29),
            validation=window(30, 39),
            test=window(40, 49),
        )
