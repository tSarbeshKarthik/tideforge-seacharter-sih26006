"""Freight ingestion, evaluation, modeling, and fail-closed serving boundaries."""

from forecasting.providers import (
    DatasetAccessError,
    FreightDataProvider,
    FreightDatasetAccessRequest,
    FreightDatasetPackage,
    SyntheticPrototypeProvider,
)
from forecasting.readiness import (
    assess_dataset_readiness,
    content_sha256,
    verify_manifest_checksum,
)
from forecasting.registry import (
    DEFAULT_EXTERNAL_SOURCE_REGISTRY_PATH,
    DEFAULT_FREIGHT_DATASET_REGISTRY_PATH,
    DEFAULT_FREIGHT_ROUTE_REGISTRY_PATH,
    DatasetRegistryError,
    load_external_source_registry,
    load_freight_dataset_registry,
    load_freight_route_registry,
    readiness_for_dataset,
)
from forecasting.runtime import (
    ModelRegistryError,
    forecast_from_registry,
    load_model_registry,
)

__all__ = [
    "DEFAULT_EXTERNAL_SOURCE_REGISTRY_PATH",
    "DEFAULT_FREIGHT_DATASET_REGISTRY_PATH",
    "DEFAULT_FREIGHT_ROUTE_REGISTRY_PATH",
    "DatasetAccessError",
    "DatasetRegistryError",
    "FreightDataProvider",
    "FreightDatasetAccessRequest",
    "FreightDatasetPackage",
    "ModelRegistryError",
    "SyntheticPrototypeProvider",
    "assess_dataset_readiness",
    "content_sha256",
    "forecast_from_registry",
    "load_external_source_registry",
    "load_freight_dataset_registry",
    "load_freight_route_registry",
    "load_model_registry",
    "readiness_for_dataset",
    "verify_manifest_checksum",
]
