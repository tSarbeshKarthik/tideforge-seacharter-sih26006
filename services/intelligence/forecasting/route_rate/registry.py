"""Separate, private, transparent JSON registry with semantic and archive identity checks."""

import hashlib
import json
import os
import platform
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from domain.external_planning import ExecutionMode, PlanningModel
from domain.freight_fixtures import HistoricalFreightFixture
from domain.route_rate_forecasting import (
    FeatureConfig,
    PromotionStatus,
    Purpose,
    RouteRateScope,
    SegmentSupport,
    SignalObservation,
    ValidationReport,
)
from forecasting.route_rate.identity import canonical_bytes, fingerprint
from forecasting.route_rate.models import NumericModel


def dependency_versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        **{name: version(name) for name in ("numpy", "scipy", "scikit-learn", "pydantic")},
    }


class RouteRateArtifact(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    purpose: Purpose
    model_id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    model_version: Literal["route-rate-1.0"] = "route-rate-1.0"
    scope: RouteRateScope
    feature_config: FeatureConfig
    dataset_id: str
    dataset_fingerprint: str
    training_cutoff: AwareDatetime
    created_at: AwareDatetime
    training_mode: ExecutionMode
    model: NumericModel
    quantile_models: tuple[NumericModel, ...]
    history: tuple[HistoricalFreightFixture, ...]
    training_signals: tuple[SignalObservation, ...]
    support: tuple[SegmentSupport, ...]
    report: ValidationReport
    dependencies: dict[str, str]
    code_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def governance(self) -> "RouteRateArtifact":
        report = self.report
        if (
            self.purpose != report.purpose
            or self.scope != report.scope
            or self.dataset_fingerprint != report.dataset_fingerprint
            or self.dataset_id != report.dataset_id
            or self.feature_config != report.feature_config
            or self.model.spec.candidate_id != report.selected_before_final_test
            or self.model.spec not in report.candidates
            or self.training_cutoff > self.created_at
            or any(f.label_available_at > self.training_cutoff for f in self.history)
            or any(s.feature_available_at > self.training_cutoff for s in self.training_signals)
        ):
            raise ValueError("Artifact lineage, selection or chronology mismatch.")
        if self.purpose == "TEST_ONLY" and (
            report.production_approved
            or report.promotion_status == PromotionStatus.CHAMPION
            or not all(f.is_synthetic for f in self.history)
            or self.training_mode != ExecutionMode.REFERENCE_DEMO
        ):
            raise ValueError("Test artifacts cannot be production champions.")
        if self.purpose == "PRODUCTION" and any(f.is_synthetic for f in self.history):
            raise ValueError("Synthetic history cannot enter production artifacts.")
        if report.production_approved and (
            self.training_mode != ExecutionMode.OPERATIONAL_DECISION_SUPPORT
            or report.promotion_status
            not in (PromotionStatus.CHAMPION, PromotionStatus.BASELINE_WINNER)
        ):
            raise ValueError(
                "Production approval requires operational rights and an approved winner."
            )
        if len({s.segment_key for s in self.support}) != len(self.support):
            raise ValueError("Duplicated segment support.")
        return self


class RegistryEntry(PlanningModel):
    model_id: str
    artifact_path: str
    artifact_semantic_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    artifact_raw_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    evaluation_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    purpose: Purpose
    promotion_status: PromotionStatus
    production_approved: bool
    dataset_fingerprint: str
    scope: RouteRateScope
    feature_version: str
    training_cutoff: AwareDatetime
    created_at: AwareDatetime
    dependencies: dict[str, str]
    interval_status: Literal["CALIBRATED", "POINT_ONLY", "NOT_CALIBRATED", "UNAVAILABLE"]
    rights_status: Literal["CLEARED", "TEST_ONLY", "BLOCKED"]
    code_version: str


class RouteRateRegistry(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    target: Literal["FIXTURE_RATE"] = "FIXTURE_RATE"
    unit: Literal["USD_PER_MT"] = "USD_PER_MT"
    entries: tuple[RegistryEntry, ...] = ()

    @model_validator(mode="after")
    def unique(self) -> "RouteRateRegistry":
        if len({e.model_id for e in self.entries}) != len(self.entries):
            raise ValueError("Duplicate model registration.")
        return self


class LoadedRegistry(PlanningModel):
    registry: RouteRateRegistry
    artifacts: tuple[RouteRateArtifact, ...]
    errors: tuple[str, ...] = ()


def entry_for(artifact: RouteRateArtifact, artifact_path: str, payload: bytes) -> RegistryEntry:
    return RegistryEntry(
        model_id=artifact.model_id,
        artifact_path=artifact_path,
        artifact_semantic_hash=fingerprint(artifact),
        artifact_raw_sha256=hashlib.sha256(payload).hexdigest(),
        evaluation_fingerprint=fingerprint(artifact.report),
        purpose=artifact.purpose,
        promotion_status=artifact.report.promotion_status,
        production_approved=artifact.report.production_approved,
        dataset_fingerprint=artifact.dataset_fingerprint,
        scope=artifact.scope,
        feature_version=artifact.feature_config.version,
        training_cutoff=artifact.training_cutoff,
        created_at=artifact.created_at,
        dependencies=artifact.dependencies,
        interval_status=artifact.report.calibration.status,
        rights_status="CLEARED"
        if artifact.report.production_approved
        else "TEST_ONLY"
        if artifact.purpose == "TEST_ONLY"
        else "BLOCKED",
        code_version=artifact.code_version,
    )


def write_artifact(artifact: RouteRateArtifact, output_dir: Path) -> Path:
    """Write new immutable files; never overwrite an existing registration or artifact."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / (artifact.model_id + ".json")
    registry_path = output_dir / "registry.json"
    payload = canonical_bytes(artifact)
    registry = RouteRateRegistry(entries=(entry_for(artifact, path.name, payload),))
    if path.exists() or registry_path.exists():
        raise ValueError("Output exists; choose a new versioned output directory.")
    with path.open("xb") as stream:
        stream.write(payload)
    with registry_path.open("xb") as stream:
        stream.write(canonical_bytes(registry))
    return registry_path


def load_registry(path: Path, *, allow_test_only: bool = False) -> LoadedRegistry:
    if path.stat().st_size > 10_000_000:
        raise ValueError("Registry exceeds size limit.")
    registry = RouteRateRegistry.model_validate_json(path.read_bytes())
    artifacts = []
    root = path.parent.resolve()
    for entry in registry.entries:
        artifact_path = (root / entry.artifact_path).resolve()
        if artifact_path.parent != root or Path(entry.artifact_path).is_absolute():
            raise ValueError("Artifact must be a local file beside its registry.")
        if artifact_path.stat().st_size > 100_000_000:
            raise ValueError("Artifact exceeds size limit.")
        payload = artifact_path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != entry.artifact_raw_sha256:
            raise ValueError("Raw artifact identity mismatch.")
        artifact = RouteRateArtifact.model_validate_json(payload)
        expected = entry_for(artifact, entry.artifact_path, payload)
        if expected != entry or fingerprint(artifact) != entry.artifact_semantic_hash:
            raise ValueError("Semantic model/registry identity mismatch.")
        if artifact.dependencies != dependency_versions():
            raise ValueError("DEPENDENCY_MISMATCH")
        if artifact.purpose == "TEST_ONLY" and not allow_test_only:
            raise ValueError("SYNTHETIC_PRODUCTION_PROHIBITED")
        artifacts.append(artifact)
    return LoadedRegistry(registry=registry, artifacts=tuple(artifacts))


def installed_registry() -> LoadedRegistry:
    configured = os.environ.get("TIDEFORGE_ROUTE_RATE_REGISTRY")
    if not configured:
        return LoadedRegistry(registry=RouteRateRegistry(), artifacts=())
    try:
        return load_registry(Path(configured))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return LoadedRegistry(registry=RouteRateRegistry(), artifacts=(), errors=(str(exc),))
