"""Synthetic-only orchestration tests; these are not market-performance evidence."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest

from domain.enums import ProvenanceQuality
from domain.freight_forecasting import (
    DatasetQualityStatus,
    FreightDatasetManifest,
    FreightMeasureType,
    FreightProviderCategory,
    LicenceStatus,
)
from domain.ml_forecasting import TargetFormulation, TargetUseStatus
from domain.provenance import Provenance
from forecasting.evaluation import FinalTestGuard
from forecasting.features import FreightSeriesPoint
from forecasting.governance import TargetAuthorizationAssessment
from forecasting.pipeline import (
    ExperimentConfiguration,
    TargetDataBlockedError,
    run_final_experiment,
)
from forecasting.readiness import content_sha256

SYNTHETIC_TEST_PAYLOAD = b"SYNTHETIC TEST ONLY; NOT FREIGHT MARKET DATA"


def _synthetic_manifest() -> FreightDatasetManifest:
    return FreightDatasetManifest(
        dataset_id="SYNTHETIC-PIPELINE-TEST",
        dataset_version="test-v1",
        title="Synthetic pipeline orchestration fixture",
        provider_category=FreightProviderCategory.SYNTHETIC,
        provider_name="TideForge test suite",
        licence_class="Test-only synthetic fixture",
        licence_status=LicenceStatus.VERIFIED,
        imported_at=datetime(2026, 9, 5, tzinfo=UTC),
        observation_period_start=date(2025, 1, 1),
        observation_period_end=date(2025, 5, 30),
        observation_count=150,
        measure_types=(FreightMeasureType.MARKET_INDEX,),
        route_coverage=("SYNTHETIC-MARKET-TEST",),
        is_synthetic=True,
        content_sha256=content_sha256(SYNTHETIC_TEST_PAYLOAD),
        quality_status=DatasetQualityStatus.VALIDATED,
        provenance=Provenance(
            source_name="TideForge synthetic test generator",
            quality_class=ProvenanceQuality.SYNTHETIC,
            is_synthetic=True,
        ),
    )


def _synthetic_points() -> tuple[FreightSeriesPoint, ...]:
    start = date(2025, 1, 1)
    return tuple(
        FreightSeriesPoint(
            observed_on=start + timedelta(days=index),
            value=100.0 + index * 0.2 + (index % 7) * 0.1,
        )
        for index in range(150)
    )


def test_pipeline_refuses_synthetic_or_unauthorized_target_by_default() -> None:
    with pytest.raises(TargetDataBlockedError, match="not authorized"):
        run_final_experiment(
            points=_synthetic_points(),
            formulation=TargetFormulation.FUTURE_INDEX_LEVEL,
            external_observations=(),
            manifest=_synthetic_manifest(),
            rights=None,
            raw_target_payload=SYNTHETIC_TEST_PAYLOAD,
            created_at=datetime(2026, 9, 5, tzinfo=UTC),
            final_test_guard=FinalTestGuard(),
        )


def test_synthetic_orchestration_fixture_records_lineage_and_one_use_holdout() -> None:
    """Patch only the separately tested rights gate to exercise downstream wiring."""
    guard = FinalTestGuard()
    authorization = TargetAuthorizationAssessment(
        status=TargetUseStatus.APPROVED,
        reasons=("SYNTHETIC_TEST_OVERRIDE_NOT_FOR_PRODUCTION",),
    )
    with patch("forecasting.pipeline.assess_target_authorization", return_value=authorization):
        completed = run_final_experiment(
            points=_synthetic_points(),
            formulation=TargetFormulation.FUTURE_INDEX_LEVEL,
            external_observations=(),
            manifest=_synthetic_manifest(),
            rights=None,
            raw_target_payload=SYNTHETIC_TEST_PAYLOAD,
            created_at=datetime(2026, 9, 5, tzinfo=UTC),
            final_test_guard=guard,
            config=ExperimentConfiguration(
                horizon_observations=14,
                minimum_train_size=30,
                validation_size=10,
                final_test_size=20,
                walk_forward_step=10,
                boost_round_candidates=(2,),
                random_seed=26006,
            ),
        )
    artifact = completed.evaluation
    assert guard.consumed
    assert artifact.data_sha256 == content_sha256(SYNTHETIC_TEST_PAYLOAD)
    assert artifact.dataset_version == "test-v1"
    assert artifact.horizon_observations == 14
    assert artifact.feature_set_version == "freight-pit-v1"
    assert artifact.model_metrics.observations == 20
    assert artifact.final_test_consumed_once is True
    assert artifact.provenance_limitations == ("SYNTHETIC_TEST_OVERRIDE_NOT_FOR_PRODUCTION",)
