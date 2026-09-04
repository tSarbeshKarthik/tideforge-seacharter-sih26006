"""Deterministic freight-dataset readiness assessment; no model training occurs."""

from __future__ import annotations

import hashlib
from collections import Counter
from itertools import pairwise

from domain.enums import ProvenanceQuality
from domain.freight_forecasting import (
    DataQualityFlag,
    DatasetQualityStatus,
    DatasetReadinessConfiguration,
    DatasetReadinessReport,
    DatasetReadinessStatus,
    FreightDatasetManifest,
    FreightMarketObservation,
    LicenceStatus,
    ObservationCoverageReport,
)


def content_sha256(payload: bytes) -> str:
    """Return the reproducible lowercase SHA-256 used by dataset manifests."""
    return hashlib.sha256(payload).hexdigest()


def verify_manifest_checksum(manifest: FreightDatasetManifest, payload: bytes) -> bool:
    """Verify bytes without storing or exposing their filesystem location."""
    return content_sha256(payload) == manifest.content_sha256


def _duplicate_count(observations: tuple[FreightMarketObservation, ...]) -> int:
    identities = [item.observation_id for item in observations]
    semantic_keys = [
        (
            item.observed_at,
            item.observation_date,
            item.measure_type,
            item.value,
            item.unit,
            item.route_id,
            item.vessel_class,
            item.vessel_imo_number,
        )
        for item in observations
    ]
    return max(len(identities) - len(set(identities)), len(semantic_keys) - len(set(semantic_keys)))


def assess_dataset_readiness(
    manifest: FreightDatasetManifest,
    observations: tuple[FreightMarketObservation, ...],
    configuration: DatasetReadinessConfiguration | None = None,
) -> DatasetReadinessReport:
    """Assess an already parsed candidate with explicit errors and warnings."""
    config = configuration or DatasetReadinessConfiguration()
    errors: list[str] = []
    warnings: list[str] = []

    if not observations:
        errors.append("NO_OBSERVATIONS: the candidate dataset contains no observations.")
    if manifest.observation_count != len(observations):
        errors.append("OBSERVATION_COUNT_MISMATCH: manifest count differs from parsed rows.")
    duplicate_count = _duplicate_count(observations)
    if duplicate_count:
        errors.append(f"DUPLICATE_OBSERVATIONS: detected {duplicate_count} duplicate row(s).")

    measure_types = tuple(sorted({item.measure_type for item in observations}, key=str))
    if config.require_single_measure_type and len(measure_types) > 1:
        errors.append("MIXED_FREIGHT_MEASURES: incompatible targets require separate datasets.")
    if any(item.measure_type not in manifest.measure_types for item in observations):
        errors.append("UNDECLARED_FREIGHT_MEASURE: observations exceed manifest coverage.")

    routes = tuple(sorted({item.route_id for item in observations}))
    if not manifest.route_coverage:
        errors.append("MISSING_ROUTE_COVERAGE: manifest has no stable route identity.")
    elif any(route not in manifest.route_coverage for route in routes):
        errors.append("UNDECLARED_ROUTE: observations exceed manifest route coverage.")

    vessel_classes = tuple(
        sorted(
            {item.vessel_class for item in observations if item.vessel_class is not None},
            key=str,
        )
    )
    if any(item not in manifest.vessel_class_coverage for item in vessel_classes):
        errors.append("UNDECLARED_VESSEL_CLASS: observations exceed manifest coverage.")

    if (
        manifest.provenance.quality_class == ProvenanceQuality.UNKNOWN
        or not manifest.provenance.source_name
        or not manifest.provenance.publisher
    ):
        errors.append("PROVENANCE_MISSING: source identity and quality must be established.")
    observation_provenance_gaps = sum(
        item.provenance.quality_class == ProvenanceQuality.UNKNOWN
        or not item.provenance.source_name
        for item in observations
    )
    if observation_provenance_gaps:
        errors.append(
            "OBSERVATION_PROVENANCE_MISSING: "
            f"{observation_provenance_gaps} observation(s) lack established source provenance."
        )
    if manifest.licence_status == LicenceStatus.UNKNOWN or not manifest.licence_class:
        errors.append("LICENCE_UNKNOWN: dataset usage rights are not established.")
    elif manifest.licence_status == LicenceStatus.RESTRICTED:
        warnings.append("LICENCE_RESTRICTED: downstream use must honor licence restrictions.")

    synthetic_count = sum(item.is_synthetic for item in observations)
    synthetic_percentage = (
        synthetic_count / len(observations) * 100 if observations else 0.0
    )
    synthetic_values = {item.is_synthetic for item in observations}
    if len(synthetic_values) > 1 and not config.allow_mixed_real_and_synthetic:
        errors.append("MIXED_SYNTHETIC_REAL: explicit opt-in is required.")
    if any(item.is_synthetic != manifest.is_synthetic for item in observations):
        errors.append("SYNTHETIC_STATUS_INCONSISTENT: rows conflict with the manifest.")

    if any(DataQualityFlag.TARGET_LEAKAGE_RISK in item.quality_flags for item in observations):
        errors.append("TARGET_LEAKAGE_RISK: a deterministic leakage indicator is present.")

    dates = sorted({item.observation_date for item in observations})
    period_start = dates[0] if dates else None
    period_end = dates[-1] if dates else None
    coverage_days = (period_end - period_start).days if period_start and period_end else None
    gaps = [(later - earlier).days for earlier, later in pairwise(dates)]
    maximum_gap = max(gaps, default=0) if dates else None
    if coverage_days is not None and coverage_days < config.minimum_temporal_coverage_days:
        warnings.append(
            "TEMPORAL_COVERAGE_BELOW_CONFIGURED_MINIMUM: "
            f"{coverage_days} < {config.minimum_temporal_coverage_days} days."
        )
    if (
        config.maximum_gap_days is not None
        and maximum_gap is not None
        and maximum_gap > config.maximum_gap_days
    ):
        warnings.append(
            f"LARGE_MISSING_INTERVAL: maximum gap {maximum_gap} days exceeds "
            f"configured {config.maximum_gap_days} days."
        )
    if period_start != manifest.observation_period_start or period_end != (
        manifest.observation_period_end
    ):
        errors.append("OBSERVATION_PERIOD_MISMATCH: manifest period differs from parsed rows.")

    if manifest.quality_status == DatasetQualityStatus.REJECTED:
        errors.append("MANIFEST_REJECTED: the dataset quality status is REJECTED.")
    elif manifest.quality_status == DatasetQualityStatus.UNASSESSED:
        warnings.append("QUALITY_UNASSESSED: source-specific review has not been completed.")
    elif manifest.quality_status == DatasetQualityStatus.VALIDATED_WITH_WARNINGS:
        warnings.append("SOURCE_WARNINGS: the manifest records known quality limitations.")

    missingness = Counter[str]()
    optional_fields = (
        "vessel_class",
        "vessel_imo_number",
        "vessel_name",
        "commodity",
        "parcel_tonnage",
        "origin_location_id",
        "destination_location_id",
        "fixture_date",
        "laycan_start",
        "laycan_end",
    )
    for item in observations:
        for field in optional_fields:
            if getattr(item, field) is None:
                missingness[field] += 1

    if errors:
        status = DatasetReadinessStatus.NOT_READY
    elif warnings:
        status = DatasetReadinessStatus.READY_WITH_WARNINGS
    else:
        status = DatasetReadinessStatus.READY
    return DatasetReadinessReport(
        dataset_id=manifest.dataset_id,
        dataset_version=manifest.dataset_version,
        status=status,
        observation_coverage=ObservationCoverageReport(
            observation_count=len(observations),
            period_start=period_start,
            period_end=period_end,
            temporal_coverage_days=coverage_days,
            maximum_observed_gap_days=maximum_gap,
        ),
        route_coverage=routes,
        vessel_class_coverage=vessel_classes,
        measure_types=measure_types,
        missingness_counts=dict(missingness),
        provenance_quality=manifest.provenance.quality_class,
        licence_status=manifest.licence_status,
        synthetic_observation_percentage=synthetic_percentage,
        critical_errors=tuple(errors),
        warnings=tuple(warnings),
        configuration=config,
    )
