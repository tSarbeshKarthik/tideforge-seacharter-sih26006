"""Freight-target provenance and data-rights gates."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from domain.enums import ProvenanceQuality
from domain.freight_forecasting import (
    FreightDatasetManifest,
    FreightMeasureType,
    LicenceStatus,
)
from domain.ml_forecasting import TargetDataRights, TargetUseStatus
from forecasting.readiness import verify_manifest_checksum


class TargetAuthorizationAssessment(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: TargetUseStatus
    reasons: tuple[str, ...]


def assess_target_authorization(
    manifest: FreightDatasetManifest,
    rights: TargetDataRights | None,
    payload: bytes,
) -> TargetAuthorizationAssessment:
    """Fail closed unless source, semantics, checksum, provenance, and use rights exist."""
    reasons: list[str] = []
    if not verify_manifest_checksum(manifest, payload):
        reasons.append("CHECKSUM_MISMATCH")
    if FreightMeasureType.MARKET_INDEX not in manifest.measure_types:
        reasons.append("PI_TARGET_NOT_DECLARED_AS_MARKET_INDEX")
    if not manifest.source_reference:
        reasons.append("ORIGINAL_SOURCE_REFERENCE_MISSING")
    if manifest.provenance.quality_class in {
        ProvenanceQuality.UNKNOWN,
        ProvenanceQuality.SYNTHETIC,
    }:
        reasons.append("TARGET_PROVENANCE_NOT_APPROVED")
    if manifest.licence_status == LicenceStatus.UNKNOWN or not manifest.licence_class:
        reasons.append("TARGET_USE_RIGHTS_UNRESOLVED")
    if rights is None:
        reasons.append("SUPPLIER_AND_REDISTRIBUTION_FACTS_MISSING")
    if reasons:
        return TargetAuthorizationAssessment(status=TargetUseStatus.BLOCKED, reasons=tuple(reasons))
    assert rights is not None
    if rights.intended_use == "RESEARCH_EVALUATION_ONLY":
        return TargetAuthorizationAssessment(
            status=TargetUseStatus.RESEARCH_EVALUATION_ONLY,
            reasons=("OUTPUTS_MUST_REMAIN_RESEARCH_EVALUATION_ONLY",),
        )
    if manifest.licence_status != LicenceStatus.VERIFIED:
        return TargetAuthorizationAssessment(
            status=TargetUseStatus.BLOCKED,
            reasons=("PRODUCTION_USE_REQUIRES_VERIFIED_LICENCE",),
        )
    return TargetAuthorizationAssessment(status=TargetUseStatus.APPROVED, reasons=())
