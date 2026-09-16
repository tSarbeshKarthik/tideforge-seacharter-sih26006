"""SYNTHETIC_PIPELINE_VALIDATION_ONLY. No observation or model here is market evidence."""

import math
from datetime import UTC, date, datetime, timedelta

import numpy as np

from domain.external_planning import ExecutionMode
from domain.freight_fixtures import FixtureSource, HistoricalFreightFixture
from domain.route_rate_forecasting import (
    FeatureConfig,
    ForecastSegment,
    HistoricalPlanningContext,
    PromotionPolicy,
    RouteRateForecastRequest,
    RouteRateScope,
    TemporalSplitConfig,
)
from forecasting.route_rate.dataset import fixture_group
from forecasting.route_rate.identity import fingerprint
from forecasting.route_rate.training import TrainingConfig
from forecasting.route_rate_readiness import FixtureDataset
from tests.external_planning_samples import basis, fixture_row


def synthetic_pipeline_inputs() -> tuple[
    tuple[FixtureDataset, ...], tuple[HistoricalPlanningContext, ...], TrainingConfig
]:
    seed = 260062
    rng = np.random.default_rng(seed)
    source = FixtureSource(
        source_id="SYNTHETIC-ROUTE-RATE-TEST-ONLY",
        source_version="generator-v1",
        raw_sha256=fingerprint({"synthetic_generator": 1, "seed": seed}),
        evidence_locator="test://synthetic-route-rate-generator-v1",
    )
    segments = tuple(
        ForecastSegment(
            origin_location_id="TERMINAL-DBCT",
            destination_location_id=port,
            route_definition_version="SYNTHETIC-TEST-ROUTE-V1",
            vessel_class=vessel,
            commodity="COKING_COAL",
        )
        for port in ("PORT-PARADIP", "PORT-VISAKHAPATNAM")
        for vessel in ("PANAMAX", "SUPRAMAX")
    )
    rows = []
    contexts = []
    start = date(2024, 1, 1)
    as_of = datetime(2026, 1, 5, tzinfo=UTC)
    for week in range(105):
        day = start + timedelta(days=week * 7)
        if day > date(2025, 12, 31):
            break
        for index, segment in enumerate(segments):
            quantity = float(60000 + rng.integers(0, 10) * 2000)
            seasonal = 1.5 * math.sin(2 * math.pi * day.timetuple().tm_yday / 365.25)
            regime = 0.004 * (day - start).days + (0.4 if week >= 75 else 0)
            target = (
                12
                + quantity * 0.0003
                + index * 1.5
                + seasonal
                + regime
                + float(rng.normal(0, 0.15))
            )
            available = datetime.combine(day + timedelta(days=1), datetime.min.time(), UTC)
            row = fixture_row(
                **source.model_dump(),
                **segment.model_dump(),
                fixture_id=f"SYNTHETIC-{week:03d}-{index}",
                source_record_id=f"TEST-ROW-{week}-{index}",
                fixture_date=day.isoformat(),
                label_available_at=available.isoformat(),
                ingested_at=as_of.isoformat(),
                cargo_quantity_mt=quantity,
                laycan_start=(day + timedelta(days=10)).isoformat(),
                laycan_end=(day + timedelta(days=15)).isoformat(),
                freight_rate_usd_per_mt=target,
                is_synthetic=True,
                provenance_quality="SYNTHETIC",
                allowed_uses=["TRAINING", "RESEARCH", "OPERATIONAL_INFERENCE"],
                rights_valid_from="2023-01-01T00:00:00Z",
                rights_valid_to="2028-01-01T00:00:00Z",
            )
            fixture = HistoricalFreightFixture.model_validate(row)
            forecast_as_of = datetime.combine(day - timedelta(days=7), datetime.min.time(), UTC)
            request = RouteRateForecastRequest.model_validate(
                {
                    "schema_version": "1.0",
                    "request_id": f"SYNTHETIC-CONTEXT-{week}-{index}",
                    "mode": "REFERENCE_DEMO",
                    "as_of": forecast_as_of,
                    **segment.model_dump(),
                    "cargo_quantity_mt": quantity,
                    "quantity_basis": "WET_METRIC_TONNE",
                    "commercial_basis": basis(),
                    "fixing_horizon_start": day,
                    "fixing_horizon_end": day,
                    "shipment_window_start": fixture.laycan_start,
                    "shipment_window_end": fixture.laycan_end,
                }
            )
            contexts.append(
                HistoricalPlanningContext(
                    fixture_group_id=fixture_group(fixture),
                    request=request,
                    feature_available_at=forecast_as_of,
                    evidence_reference="test://synthetic-planning-context",
                    is_synthetic=True,
                )
            )
            rows.append(row)
    scope = RouteRateScope(
        scope_id="SYNTHETIC-POOLED-TEST-V1",
        strategy="POOLED",
        segments=segments,
        commercial_basis=basis(),
        quantity_basis="WET_METRIC_TONNE",
        minimum_cargo_mt=60000,
        maximum_cargo_mt=78000,
        minimum_fixing_horizon_days=7,
        maximum_fixing_horizon_days=7,
        minimum_laycan_lead_days=10,
        maximum_laycan_lead_days=10,
        maximum_laycan_width_days=5,
        training_start=start,
        training_end=date(2025, 12, 31),
        minimum_training_observations=40,
        minimum_segment_observations=10,
        minimum_segment_test_observations=4,
    )
    config = TrainingConfig(
        scope=scope,
        mode=ExecutionMode.REFERENCE_DEMO,
        purpose="TEST_ONLY",
        as_of=as_of,
        features=FeatureConfig(),
        splits=TemporalSplitConfig(
            minimum_training_days=180,
            validation_days=56,
            validation_folds=2,
            calibration_days=84,
            final_test_days=84,
            embargo_days=7,
            evaluation_end=date(2025, 12, 31),
        ),
        policy=PromotionPolicy(),
        random_seed=seed,
        code_version="SYNTHETIC-TEST-GENERATOR-V1",
    )
    return (FixtureDataset(source, tuple(rows)),), tuple(contexts), config


def serving_request(
    context: HistoricalPlanningContext, config: TrainingConfig
) -> RouteRateForecastRequest:
    fixing = config.as_of.date() + timedelta(days=7)
    return context.request.model_copy(
        update={
            "as_of": config.as_of,
            "fixing_horizon_start": fixing,
            "fixing_horizon_end": fixing,
            "shipment_window_start": fixing + timedelta(days=10),
            "shipment_window_end": fixing + timedelta(days=15),
        }
    )
