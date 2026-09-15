"""Names and evidence pointers are not operational clearance or berth limits."""

from typing import Literal

from pydantic import Field, model_validator

from domain.external_planning import PlanningModel, ReadinessStatus


class PlanningLocation(PlanningModel):
    location_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    country_iso2: str = Field(pattern=r"^[A-Z]{2}$")
    kind: Literal["COUNTRY", "PORT", "TERMINAL", "UNRESOLVED_AREA"]
    roles: tuple[Literal["ORIGIN", "DESTINATION"], ...]
    route_endpoint_resolved: bool
    evidence_status: Literal["REFERENCE_PRESENT", "EVIDENCE_REQUIRED"]
    readiness_status: ReadinessStatus
    reference_paths: tuple[str, ...]
    notes: str


class PlanningLocationRegistry(PlanningModel):
    schema_version: Literal["1.0"]
    locations: tuple[PlanningLocation, ...]

    @model_validator(mode="after")
    def unique_ids(self) -> "PlanningLocationRegistry":
        ids = [item.location_id for item in self.locations]
        if len(ids) != len(set(ids)):
            raise ValueError("Planning location identities must be unique.")
        return self
