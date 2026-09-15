"""Commercial cost inclusions only; does not calculate or change voyage economics."""

from enum import StrEnum

from pydantic import Field, model_validator

from domain.external_planning import PlanningModel


class CommercialPerspective(StrEnum):
    CHARTERER = "CHARTERER"
    OWNER_OPERATOR = "OWNER_OPERATOR"
    WHOLE_SYSTEM_ANALYTICAL = "WHOLE_SYSTEM_ANALYTICAL"


class CostComponent(StrEnum):
    QUOTED_FREIGHT = "QUOTED_FREIGHT"
    BUNKER = "BUNKER"
    HIRE = "HIRE"
    PORT = "PORT"
    BALLAST = "BALLAST"
    WAITING = "WAITING"
    CARGO_HANDLING = "CARGO_HANDLING"
    INSURANCE = "INSURANCE"
    PENALTIES = "PENALTIES"


class CostTreatment(StrEnum):
    SEPARATE = "SEPARATE"
    INCLUDED_IN_FREIGHT = "INCLUDED_IN_FREIGHT"
    EXCLUDED = "EXCLUDED"
    UNKNOWN = "UNKNOWN"


class CostAllocation(PlanningModel):
    component: CostComponent
    treatment: CostTreatment
    evidence_reference: str | None = Field(min_length=1)


class CommercialCostScope(PlanningModel):
    cost_scope_id: str = Field(min_length=1)
    perspective: CommercialPerspective
    allocations: tuple[CostAllocation, ...]

    @model_validator(mode="after")
    def complete_partition(self) -> "CommercialCostScope":
        components = [item.component for item in self.allocations]
        if len(components) != len(set(components)) or set(components) != set(CostComponent):
            raise ValueError("Every cost component must appear exactly once, including UNKNOWNs.")
        treatments = {item.component: item.treatment for item in self.allocations}
        if treatments[CostComponent.QUOTED_FREIGHT] == CostTreatment.INCLUDED_IN_FREIGHT:
            raise ValueError("Quoted freight cannot include itself.")
        if CostTreatment.INCLUDED_IN_FREIGHT in treatments.values() and (
            treatments[CostComponent.QUOTED_FREIGHT] != CostTreatment.SEPARATE
        ):
            raise ValueError("Included cost lines require a separately accounted freight quote.")
        return self

    def is_resolved(self) -> bool:
        return all(
            item.treatment != CostTreatment.UNKNOWN and item.evidence_reference is not None
            for item in self.allocations
        )

    def comparison_key(self) -> tuple[object, ...]:
        # Evidence identifiers do not change economics; inclusion structures do.
        return (
            self.cost_scope_id,
            self.perspective,
            tuple(
                sorted((item.component.value, item.treatment.value) for item in self.allocations)
            ),
        )
