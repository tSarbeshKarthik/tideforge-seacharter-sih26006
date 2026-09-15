"""Versioned route-rate readiness boundary; deliberately contains no forecast request."""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from domain.enums import CommodityType
from domain.external_planning import (
    ExecutionMode,
    PlanningModel,
    PlanningReason,
    PlanningVesselClass,
    ReadinessCheck,
    ReadinessStatus,
    RouteRateModelReadiness,
)
from domain.freight_fixtures import CommercialRateBasis


class RouteRateReadinessRequest(PlanningModel):
    schema_version: Literal["1.0"]
    request_id: str = Field(min_length=1)
    mode: ExecutionMode
    as_of: AwareDatetime
    origin_location_id: str = Field(min_length=1)
    destination_location_id: str = Field(min_length=1)
    route_definition_version: str = Field(min_length=1)
    vessel_class: PlanningVesselClass
    commodity: CommodityType
    cargo_quantity_mt: float = Field(gt=0)
    quantity_basis: Literal["WET_METRIC_TONNE", "DRY_METRIC_TONNE"]
    commercial_basis: CommercialRateBasis
    fixing_horizon_start: date
    fixing_horizon_end: date
    shipment_window_start: date
    shipment_window_end: date

    @field_validator("cargo_quantity_mt", mode="before")
    @classmethod
    def numeric_not_boolean(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError(PlanningReason.INVALID_QUANTITY.value)
        return value

    @model_validator(mode="after")
    def ordered_windows(self) -> "RouteRateReadinessRequest":
        if (
            self.fixing_horizon_start < self.as_of.date()
            or self.fixing_horizon_start > self.fixing_horizon_end
            or self.shipment_window_start > self.shipment_window_end
            or self.fixing_horizon_end > self.shipment_window_end
            or self.shipment_window_start < self.as_of.date()
        ):
            raise ValueError(PlanningReason.INVALID_DATE.value)
        if self.origin_location_id == self.destination_location_id:
            raise ValueError(PlanningReason.ROUTE_IDENTITY_UNRESOLVED.value)
        return self


class RouteRateDataReadiness(PlanningModel):
    status: ReadinessStatus
    eligible_fixture_count: int = Field(ge=0)
    rejected_fixture_count: int = Field(ge=0)
    ineligible_fixture_count: int = Field(ge=0)
    earliest_fixture: date | None
    latest_fixture: date | None
    temporal_coverage_days: int | None = Field(ge=0)
    route_support: bool
    vessel_class_support: bool
    commodity_support: bool
    rate_basis_support: bool
    quantity_support: bool
    rights_status: ReadinessCheck
    comparability_status: ReadinessCheck
    blocked_reasons: tuple[PlanningReason, ...]
    statistical_sufficiency: Literal["NOT_ASSESSED"] = "NOT_ASSESSED"
    source_checksums: tuple[str, ...]


class RouteRateReadinessResponse(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    request: RouteRateReadinessRequest
    data_readiness: RouteRateDataReadiness
    model_readiness: RouteRateModelReadiness
    operational_readiness: ReadinessCheck
