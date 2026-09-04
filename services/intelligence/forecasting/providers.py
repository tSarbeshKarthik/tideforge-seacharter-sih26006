"""Rights-aware freight-data provider boundary and synthetic safety provider."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from domain.enums import ProvenanceQuality
from domain.freight_forecasting import (
    FreightDatasetManifest,
    FreightMarketObservation,
    FreightProviderCategory,
)
from domain.provenance import Provenance


class FreightDatasetAccessRequest(BaseModel):
    """Explicit authorization flags for loading a dataset into future experiments."""

    model_config = ConfigDict(frozen=True)

    dataset_id: str = Field(min_length=1)
    allow_synthetic: bool = False


class FreightDatasetPackage(BaseModel):
    """Parsed dataset package; readiness is assessed separately and deterministically."""

    model_config = ConfigDict(frozen=True)

    manifest: FreightDatasetManifest
    observations: tuple[FreightMarketObservation, ...]


class FreightDataProvider(Protocol):
    """Capability contract for enterprise, licensed, research, or synthetic sources."""

    provider_category: FreightProviderCategory
    provenance: Provenance

    def list_manifests(self) -> tuple[FreightDatasetManifest, ...]: ...

    def load_dataset(self, request: FreightDatasetAccessRequest) -> FreightDatasetPackage: ...


class DatasetAccessError(ValueError):
    """Dataset is unknown or its source-class safety gate was not satisfied."""


class SyntheticPrototypeProvider:
    """In-memory test/prototype provider that can never masquerade as a real source."""

    provider_category = FreightProviderCategory.SYNTHETIC

    def __init__(self, datasets: tuple[FreightDatasetPackage, ...]) -> None:
        for dataset in datasets:
            if not dataset.manifest.is_synthetic:
                raise ValueError("Synthetic provider accepts only synthetic manifests.")
            if any(not item.is_synthetic for item in dataset.observations):
                raise ValueError("Synthetic provider accepts only synthetic observations.")
        self._datasets = datasets
        self.provenance = (
            datasets[0].manifest.provenance
            if datasets
            else Provenance(
                source_name="TideForge Synthetic Prototype Provider",
                quality_class=ProvenanceQuality.SYNTHETIC,
                is_synthetic=True,
                notes="No dataset loaded; test/prototype capability only.",
            )
        )

    def list_manifests(self) -> tuple[FreightDatasetManifest, ...]:
        return tuple(dataset.manifest for dataset in self._datasets)

    def load_dataset(self, request: FreightDatasetAccessRequest) -> FreightDatasetPackage:
        dataset = next(
            (
                item
                for item in self._datasets
                if item.manifest.dataset_id == request.dataset_id
            ),
            None,
        )
        if dataset is None:
            raise DatasetAccessError(f"Unknown dataset identifier: {request.dataset_id}")
        if not request.allow_synthetic:
            raise DatasetAccessError("Synthetic datasets require explicit allow_synthetic=true.")
        return dataset
