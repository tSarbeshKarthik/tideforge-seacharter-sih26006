"""Tests for freight target data-rights and licensing gates."""

from __future__ import annotations

from datetime import UTC, date, datetime

from domain.enums import ProvenanceQuality, VesselSizeClass
from domain.freight_forecasting import (
    DatasetQualityStatus,
    FreightDatasetManifest,
    FreightMeasureType,
    FreightProviderCategory,
    LicenceStatus,
)
from domain.ml_forecasting import TargetDataRights, TargetUseStatus
from domain.provenance import Provenance
from forecasting.governance import assess_target_authorization
from forecasting.readiness import content_sha256

PAYLOAD = b"SYNTHETIC TEST-ONLY PI DATA; NOT REAL MARKET DATA"


def _manifest(**updates: object) -> FreightDatasetManifest:
    payload: dict[str, object] = {
        "dataset_id": "TEST-ONLY-PI",
        "dataset_version": "1",
        "title": "Synthetic-shaped authorization fixture; contains no real observations",
        "provider_category": FreightProviderCategory.ENTERPRISE,
        "provider_name": "Test provider",
        "licence_class": "Test fixture authorization",
        "licence_status": LicenceStatus.VERIFIED,
        "source_reference": "test://fixture",
        "imported_at": datetime(2026, 9, 5, tzinfo=UTC),
        "observation_period_start": date(2018, 1, 1),
        "observation_period_end": date(2019, 1, 1),
        "observation_count": 1,
        "measure_types": (FreightMeasureType.MARKET_INDEX,),
        "route_coverage": ("MARKET-PANAMAX",),
        "vessel_class_coverage": (VesselSizeClass.PANAMAX,),
        "is_synthetic": False,
        "content_sha256": content_sha256(PAYLOAD),
        "quality_status": DatasetQualityStatus.VALIDATED,
        "provenance": Provenance(
            source_name="Test fixture source",
            publisher="Test fixture publisher",
            quality_class=ProvenanceQuality.ENTERPRISE,
            is_synthetic=False,
        ),
    }
    payload.update(updates)
    return FreightDatasetManifest(**payload)  # type: ignore[arg-type]


def _rights(intended_use: str = "PRODUCTION") -> TargetDataRights:
    return TargetDataRights(
        supplied_by="Test fixture author",
        redistribution_permitted=False,
        intended_use=intended_use,  # type: ignore[arg-type]
        column_semantics={
            "Date": "Synthetic-shaped test observation date",
            "HSI": "Synthetic-shaped test Handysize index",
            "SI": "Synthetic-shaped test Supramax index",
            "PI": "Synthetic-shaped test Panamax index",
            "CI": "Synthetic-shaped test Capesize index",
            "DTI": "Synthetic-shaped test dry time-charter index",
            "CTI": "Synthetic-shaped test container time-charter index",
        },
    )


def test_target_requires_rights_supplier_and_column_semantics() -> None:
    assessment = assess_target_authorization(_manifest(), None, PAYLOAD)
    assert assessment.status == TargetUseStatus.BLOCKED
    assert "SUPPLIER_AND_REDISTRIBUTION_FACTS_MISSING" in assessment.reasons


def test_target_checksum_and_licence_fail_closed() -> None:
    checksum = assess_target_authorization(_manifest(), _rights(), b"changed")
    assert checksum.status == TargetUseStatus.BLOCKED
    unknown = assess_target_authorization(
        _manifest(licence_status=LicenceStatus.UNKNOWN, licence_class=None),
        _rights(),
        PAYLOAD,
    )
    assert unknown.status == TargetUseStatus.BLOCKED
    assert "TARGET_USE_RIGHTS_UNRESOLVED" in unknown.reasons


def test_research_only_rights_never_become_production_approval() -> None:
    assessment = assess_target_authorization(
        _manifest(provider_category=FreightProviderCategory.RESEARCH),
        _rights("RESEARCH_EVALUATION_ONLY"),
        PAYLOAD,
    )
    assert assessment.status == TargetUseStatus.RESEARCH_EVALUATION_ONLY


def test_complete_verified_target_metadata_can_pass_gate() -> None:
    assert assess_target_authorization(_manifest(), _rights(), PAYLOAD).status == (
        TargetUseStatus.APPROVED
    )
