"""Position and commercial availability are independent evidence, never inferred from AIS."""

import math
from datetime import timedelta

from domain.planning_inputs import VesselInput, VesselPosition
from domain.planning_results import PositioningResult
from domain.procurement import ProcurementRequest
from optimization.planning_evidence import PlanningCatalog, distance_for


def assess_positioning(
    v: VesselInput,
    origin: str,
    p: ProcurementRequest,
    catalog: PlanningCatalog,
    position: VesselPosition | None = None,
) -> PositioningResult:
    pos = position or v.position
    if pos is None or not pos.evidence.usable(p) or pos.observed_at > p.as_of:
        return PositioningResult(status="POSITIONING_UNKNOWN", reasons=("POSITION_REQUIRED",))
    if pos.commercially_available_from is None:
        return PositioningResult(
            status="POSITIONING_UNKNOWN",
            starting_location=pos.location_id,
            position_observed_at=pos.observed_at.isoformat(),
            reasons=("COMMERCIAL_AVAILABILITY_REQUIRED",),
        )
    if any(not c.evidence.usable(p) for c in v.commitments):
        return PositioningResult(status="POSITIONING_UNKNOWN", reasons=("COMMITMENT_RIGHTS",))
    distance, evidence, _ = distance_for(pos.location_id, origin, p, catalog)
    if distance is None or (distance > 0 and pos.ballast_speed_knots is None):
        return PositioningResult(
            status="POSITIONING_UNKNOWN",
            starting_location=pos.location_id,
            position_observed_at=pos.observed_at.isoformat(),
            reasons=("BALLAST_ROUTE_OR_SPEED_REQUIRED",),
        )
    days = (
        distance / (24 * pos.ballast_speed_knots) if distance and pos.ballast_speed_knots else 0.0
    )
    fuel = days * pos.ballast_fuel_mt_per_day if pos.ballast_fuel_mt_per_day is not None else None
    cost = (
        fuel * pos.bunker_usd_per_mt
        if fuel is not None and pos.bunker_usd_per_mt is not None
        else None
    )
    if distance == 0:
        fuel, cost = 0.0, 0.0  # Proven no movement; not an imputed missing input.
    available = max(pos.commercially_available_from, p.as_of.date(), pos.observed_at.date())
    return PositioningResult(
        status="KNOWN",
        starting_location=pos.location_id,
        position_observed_at=pos.observed_at.isoformat(),
        distance_nm=distance,
        ballast_days=days,
        ballast_fuel_mt=fuel,
        ballast_cost_usd=cost,
        available_at_loading=available + timedelta(days=math.ceil(days)),
        evidence=tuple(x for x in (evidence, pos.evidence.reference) if x),
    )
