"""Operator-supplied planning scope, not a charter instruction or inferred vessel."""

from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool, StrictInt, field_validator, model_validator

from domain.enums import CommodityType, ProvenanceQuality, RiskProfile
from domain.external_planning import (
    ExecutionMode,
    PlanningModel,
    PlanningReason,
    PlanningVesselClass,
    ReadinessCheck,
    RouteRateModelReadiness,
)
from domain.freight_fixtures import CommercialRateBasis
from domain.route_rate import RouteRateReadinessResponse


class OperatorEvidence(PlanningModel):
    field_name: str = Field(min_length=1)
    source_reference: str = Field(min_length=1)
    available_at: AwareDatetime
    provenance_quality: ProvenanceQuality
    is_assumption: StrictBool


class VoyageCountConstraint(PlanningModel):
    minimum: StrictInt = Field(gt=0)
    maximum: StrictInt = Field(gt=0)

    @model_validator(mode="after")
    def ordered(self) -> "VoyageCountConstraint":
        if self.minimum > self.maximum:
            raise ValueError("INVALID_QUANTITY: voyage bounds are reversed.")
        return self


class DeliveryRequirement(PlanningModel):
    delivery_by: date
    quantity_mt: float = Field(gt=0, strict=True)


class InventoryRequirements(PlanningModel):
    current_stock_mt: float = Field(ge=0, strict=True)
    minimum_stock_mt: float = Field(ge=0, strict=True)
    daily_consumption_mt: float = Field(ge=0, strict=True)
    measured_at: AwareDatetime


class ProcurementRequest(PlanningModel):
    schema_version: Literal["1.0"]
    request_id: str = Field(min_length=1)
    mode: ExecutionMode
    as_of: AwareDatetime
    commodity: CommodityType
    total_cargo_quantity_mt: float = Field(gt=0, strict=True)
    quantity_basis: Literal["WET_METRIC_TONNE", "DRY_METRIC_TONNE"]
    origin_location_id: str = Field(min_length=1)
    destination_location_id: str = Field(min_length=1)
    route_definition_version: str = Field(min_length=1)
    shipment_window_start: date
    shipment_window_end: date
    contract_horizon_start: date
    contract_horizon_end: date
    permitted_vessel_classes: tuple[PlanningVesselClass, ...] = Field(min_length=1)
    preferred_vessel_classes: tuple[PlanningVesselClass, ...]
    risk_preference: RiskProfile
    commercial_basis: CommercialRateBasis
    number_of_voyages: VoyageCountConstraint | None = None
    minimum_parcel_mt: float | None = Field(default=None, gt=0, strict=True)
    maximum_parcel_mt: float | None = Field(default=None, gt=0, strict=True)
    inventory_requirements: InventoryRequirements | None = None
    delivery_requirements: tuple[DeliveryRequirement, ...] | None = None
    operator_evidence: tuple[OperatorEvidence, ...]

    @field_validator("operator_evidence")
    @classmethod
    def known_evidence_fields(
        cls, values: tuple[OperatorEvidence, ...]
    ) -> tuple[OperatorEvidence, ...]:
        names = [item.field_name for item in values]
        if len(names) != len(set(names)) or any(
            name not in cls.model_fields or name == "operator_evidence" for name in names
        ):
            raise ValueError("OPERATOR_EVIDENCE_REQUIRED: duplicate or unknown evidence field.")
        return values

    @model_validator(mode="after")
    def coherent_request(self) -> "ProcurementRequest":
        if not (
            self.as_of.date()
            <= self.contract_horizon_start
            <= self.shipment_window_start
            <= self.shipment_window_end
            <= self.contract_horizon_end
        ):
            raise ValueError(PlanningReason.INVALID_DATE.value)
        if self.origin_location_id == self.destination_location_id:
            raise ValueError(PlanningReason.ROUTE_IDENTITY_UNRESOLVED.value)
        permitted, preferred = self.permitted_vessel_classes, self.preferred_vessel_classes
        if (
            len(set(permitted)) != len(permitted)
            or len(set(preferred)) != len(preferred)
            or not set(preferred).issubset(permitted)
        ):
            raise ValueError(PlanningReason.UNSUPPORTED_VESSEL_CLASS.value)
        low, high = self.minimum_parcel_mt, self.maximum_parcel_mt
        if (low is not None and low > self.total_cargo_quantity_mt) or (
            low is not None and high is not None and low > high
        ):
            raise ValueError(PlanningReason.INVALID_QUANTITY.value)
        voyages = self.number_of_voyages
        if voyages is not None and (
            (low is not None and voyages.minimum * low > self.total_cargo_quantity_mt)
            or (high is not None and voyages.maximum * high < self.total_cargo_quantity_mt)
        ):
            raise ValueError("INVALID_QUANTITY: parcel and voyage bounds cannot cover cargo.")
        if low is not None and high is not None:
            # Decimal ratios avoid float overflow for finite, positive boundary inputs.
            total = Decimal(str(self.total_cargo_quantity_mt))
            smallest_count = max(
                int((total / Decimal(str(high))).to_integral_value(rounding=ROUND_CEILING)),
                voyages.minimum if voyages else 1,
            )
            largest_count = int(
                (total / Decimal(str(low))).to_integral_value(rounding=ROUND_FLOOR)
            )
            if voyages:
                largest_count = min(largest_count, voyages.maximum)
            if smallest_count > largest_count:
                raise ValueError(
                    "INVALID_QUANTITY: no integer voyage count satisfies parcel bounds."
                )
        deliveries = self.delivery_requirements
        if deliveries is not None and (
            not deliveries
            or sum(item.quantity_mt for item in deliveries) > self.total_cargo_quantity_mt
            or any(
                not self.shipment_window_start <= item.delivery_by <= self.shipment_window_end
                for item in deliveries
            )
        ):
            raise ValueError("INVALID_QUANTITY: delivery obligations exceed the request scope.")
        if self.inventory_requirements and self.inventory_requirements.measured_at > self.as_of:
            raise ValueError(PlanningReason.UNAVAILABLE_AT_AS_OF.value)
        return self


class ProcurementReadinessResponse(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    request: ProcurementRequest
    operator_request_validity: ReadinessCheck
    route_rate_data: ReadinessCheck
    route_rate_model: RouteRateModelReadiness
    route_rate_assessments: tuple[RouteRateReadinessResponse, ...]
    origin_operational_evidence: ReadinessCheck
    destination_operational_evidence: ReadinessCheck
    vessel_class_evidence: ReadinessCheck
    voyage_economic_inputs: ReadinessCheck
    contract_inputs: ReadinessCheck
    optimization_readiness: ReadinessCheck
    execution_readiness: ReadinessCheck
    recommendation: None = None
