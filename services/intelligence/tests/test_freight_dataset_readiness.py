"""Dataset manifest, provider safety, and deterministic readiness tests."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError

from domain.enums import Currency, ProvenanceQuality, VesselSizeClass
from domain.freight_forecasting import (
    DataQualityFlag,
    DatasetQualityStatus,
    DatasetReadinessConfiguration,
    DatasetReadinessStatus,
    FreightDatasetManifest,
    FreightMarketObservation,
    FreightMeasureType,
    FreightProviderCategory,
    FreightUnit,
    LicenceStatus,
)
from domain.provenance import SYNTHETIC_PROVENANCE, Provenance
from forecasting import (
    DatasetAccessError,
    FreightDatasetAccessRequest,
    FreightDatasetPackage,
    SyntheticPrototypeProvider,
    assess_dataset_readiness,
    content_sha256,
    verify_manifest_checksum,
)

NOW = datetime(2026, 9, 4, 12, tzinfo=UTC)
ROUTE_ID = "TF-ROUTE-QLD-PARADIP-COKING-COAL"
PAYLOAD = b"SYNTHETIC TEST DATASET - NOT REAL MARKET DATA\n"


def real_provenance() -> Provenance:
    return Provenance(
        source_name="Authorized enterprise test source",
        publisher="Test publisher",
        retrieved_at=NOW,
        license_class="Test-only",
        quality_class=ProvenanceQuality.ENTERPRISE,
        is_synthetic=False,
    )


def observation(
    day: int,
    *,
    value: float = 10.0,
    measure: FreightMeasureType = FreightMeasureType.VOYAGE_RATE_USD_PER_TONNE,
    unit: FreightUnit = FreightUnit.USD_PER_METRIC_TONNE,
    synthetic: bool = False,
    flags: tuple[DataQualityFlag, ...] = (),
) -> FreightMarketObservation:
    observed_at = NOW - timedelta(days=day)
    return FreightMarketObservation(
        observed_at=observed_at,
        observation_date=observed_at.date(),
        measure_type=measure,
        value=value,
        unit=unit,
        currency=None if measure == FreightMeasureType.MARKET_INDEX else Currency.USD,
        route_id=ROUTE_ID,
        vessel_class=VesselSizeClass.CAPESIZE,
        provenance=SYNTHETIC_PROVENANCE if synthetic else real_provenance(),
        is_synthetic=synthetic,
        quality_flags=flags,
        notes="Synthetic deterministic test row." if synthetic else "Contract test row.",
    )


def manifest(
    observations: tuple[FreightMarketObservation, ...],
    **updates: object,
) -> FreightDatasetManifest:
    dates = sorted(item.observation_date for item in observations)
    synthetic = bool(observations and observations[0].is_synthetic)
    payload: dict[str, object] = {
        "dataset_id": "SYNTHETIC-TEST-DATASET" if synthetic else "ENTERPRISE-TEST-DATASET",
        "dataset_version": "1.0.0",
        "title": "Synthetic test dataset" if synthetic else "Authorized test dataset",
        "provider_category": (
            FreightProviderCategory.SYNTHETIC
            if synthetic
            else FreightProviderCategory.ENTERPRISE
        ),
        "provider_name": "TideForge deterministic test provider",
        "licence_class": "Internal test-only",
        "licence_status": LicenceStatus.VERIFIED,
        "source_reference": "Test fixture; no external market data",
        "imported_at": NOW,
        "observation_period_start": dates[0] if dates else None,
        "observation_period_end": dates[-1] if dates else None,
        "observation_count": len(observations),
        "measure_types": tuple(dict.fromkeys(item.measure_type for item in observations))
        or (FreightMeasureType.VOYAGE_RATE_USD_PER_TONNE,),
        "route_coverage": (ROUTE_ID,),
        "vessel_class_coverage": (VesselSizeClass.CAPESIZE,),
        "is_synthetic": synthetic,
        "content_sha256": content_sha256(PAYLOAD),
        "quality_status": DatasetQualityStatus.VALIDATED,
        "known_limitations": ("Deterministic test fixture only.",),
        "provenance": SYNTHETIC_PROVENANCE if synthetic else real_provenance(),
    }
    payload.update(updates)
    return FreightDatasetManifest(**payload)  # type: ignore[arg-type]


def ready_observations() -> tuple[FreightMarketObservation, ...]:
    return (observation(10, value=10.0), observation(5, value=11.0))


def test_manifest_checksum_verification_is_exact() -> None:
    item = manifest(ready_observations())
    assert verify_manifest_checksum(item, PAYLOAD) is True
    assert verify_manifest_checksum(item, PAYLOAD + b"changed") is False


def test_malformed_manifest_requires_checksum_and_valid_period() -> None:
    payload = manifest(ready_observations()).model_dump()
    payload.pop("content_sha256")
    with pytest.raises(ValidationError):
        FreightDatasetManifest.model_validate(payload)
    payload = manifest(ready_observations()).model_dump()
    payload["observation_period_start"] = date(2026, 9, 1)
    payload["observation_period_end"] = date(2026, 8, 1)
    with pytest.raises(ValidationError, match="must not precede"):
        FreightDatasetManifest.model_validate(payload)


def test_synthetic_manifest_cannot_use_real_provider_category() -> None:
    rows = (observation(2, synthetic=True),)
    with pytest.raises(ValidationError, match="SYNTHETIC provider category"):
        manifest(rows, provider_category=FreightProviderCategory.ENTERPRISE)


def test_ready_dataset_has_no_fake_composite_score() -> None:
    rows = ready_observations()
    report = assess_dataset_readiness(manifest(rows), rows)
    assert report.status == DatasetReadinessStatus.READY
    assert report.critical_errors == report.warnings == ()
    assert "score" not in report.model_fields


def test_configured_temporal_thresholds_produce_explained_warnings() -> None:
    rows = ready_observations()
    report = assess_dataset_readiness(
        manifest(rows, licence_status=LicenceStatus.RESTRICTED),
        rows,
        DatasetReadinessConfiguration(
            minimum_temporal_coverage_days=30,
            maximum_gap_days=3,
        ),
    )
    assert report.status == DatasetReadinessStatus.READY_WITH_WARNINGS
    assert any("TEMPORAL_COVERAGE" in item for item in report.warnings)
    assert any("LARGE_MISSING_INTERVAL" in item for item in report.warnings)
    assert any("LICENCE_RESTRICTED" in item for item in report.warnings)


def test_empty_dataset_is_not_ready_without_arbitrary_row_threshold() -> None:
    item = manifest(
        (),
        observation_count=0,
        observation_period_start=None,
        observation_period_end=None,
    )
    report = assess_dataset_readiness(item, ())
    assert report.status == DatasetReadinessStatus.NOT_READY
    assert any("NO_OBSERVATIONS" in error for error in report.critical_errors)
    assert report.configuration.minimum_temporal_coverage_days == 0


def test_duplicate_observations_are_not_ready() -> None:
    row = observation(10)
    rows = (row, row)
    report = assess_dataset_readiness(manifest(rows), rows)
    assert report.status == DatasetReadinessStatus.NOT_READY
    assert any("DUPLICATE_OBSERVATIONS" in error for error in report.critical_errors)


def test_mixed_incompatible_freight_measures_are_not_ready() -> None:
    rows = (
        observation(10),
        observation(
            5,
            value=1000.0,
            measure=FreightMeasureType.MARKET_INDEX,
            unit=FreightUnit.INDEX_POINTS,
        ),
    )
    report = assess_dataset_readiness(manifest(rows), rows)
    assert report.status == DatasetReadinessStatus.NOT_READY
    assert any("MIXED_FREIGHT_MEASURES" in error for error in report.critical_errors)


def test_missing_provenance_and_licence_are_not_ready() -> None:
    rows = ready_observations()
    unknown = Provenance()
    item = manifest(
        rows,
        licence_class=None,
        licence_status=LicenceStatus.UNKNOWN,
        provenance=unknown,
    )
    report = assess_dataset_readiness(item, rows)
    assert report.status == DatasetReadinessStatus.NOT_READY
    assert any("PROVENANCE_MISSING" in error for error in report.critical_errors)
    assert any("LICENCE_UNKNOWN" in error for error in report.critical_errors)


def test_unknown_observation_provenance_is_not_ready_even_with_valid_manifest() -> None:
    row = observation(10).model_copy(update={"provenance": Provenance()})
    rows = (FreightMarketObservation.model_validate(row.model_dump()),)
    report = assess_dataset_readiness(manifest(rows), rows)
    assert report.status == DatasetReadinessStatus.NOT_READY
    assert any(
        "OBSERVATION_PROVENANCE_MISSING" in error for error in report.critical_errors
    )


def test_deterministic_target_leakage_flag_is_not_ready() -> None:
    rows = (observation(10, flags=(DataQualityFlag.TARGET_LEAKAGE_RISK,)),)
    report = assess_dataset_readiness(manifest(rows), rows)
    assert report.status == DatasetReadinessStatus.NOT_READY
    assert any("TARGET_LEAKAGE_RISK" in error for error in report.critical_errors)


def test_synthetic_provider_exposes_provenance_and_requires_explicit_access() -> None:
    rows = (observation(10, synthetic=True),)
    package = FreightDatasetPackage(manifest=manifest(rows), observations=rows)
    provider = SyntheticPrototypeProvider((package,))
    assert provider.provider_category == FreightProviderCategory.SYNTHETIC
    assert provider.provenance.quality_class == ProvenanceQuality.SYNTHETIC
    assert provider.list_manifests() == (package.manifest,)
    with pytest.raises(DatasetAccessError, match="explicit"):
        provider.load_dataset(FreightDatasetAccessRequest(dataset_id=package.manifest.dataset_id))
    loaded = provider.load_dataset(
        FreightDatasetAccessRequest(
            dataset_id=package.manifest.dataset_id,
            allow_synthetic=True,
        )
    )
    assert all(item.is_synthetic for item in loaded.observations)


def test_synthetic_provider_rejects_real_packages() -> None:
    rows = ready_observations()
    package = FreightDatasetPackage(manifest=manifest(rows), observations=rows)
    with pytest.raises(ValueError, match="only synthetic"):
        SyntheticPrototypeProvider((package,))
