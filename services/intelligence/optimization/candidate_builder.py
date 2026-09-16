"""Deterministic server-side cross product of supplied vessels, positions and routes."""

import math
from itertools import product

from decision.planning_identity import planning_hash
from domain.enums import FeasibilityStatus as F
from domain.planning_inputs import ProcurementPlanRequest, RouteChoice, VesselInput
from domain.planning_results import (
    ConstraintResult,
    ParcelAnalysis,
    PlanningFeasibilityResult,
    PositioningResult,
    VesselCandidate,
)
from optimization.planning_evidence import (
    PlanningCatalog,
    berth_choices,
    distance_for,
    port_feasibility,
)
from voyage.positioning import assess_positioning


def parcel_capacity(v: VesselInput) -> float | None:
    cap = v.usable_capacity_mt
    if cap is None:
        return None  # DWT is never implicitly cargo capacity.
    if v.cubic_capacity_m3 is not None:
        if v.stowage_factor_m3_per_mt is None:
            return None
        cap = min(cap, v.cubic_capacity_m3 / v.stowage_factor_m3_per_mt)
    if v.draft_limited_cargo_mt is not None:
        cap = min(cap, v.draft_limited_cargo_mt)
    return cap


def build_candidates(
    r: ProcurementPlanRequest, catalog: PlanningCatalog
) -> tuple[VesselCandidate, ...]:
    p = r.procurement
    primary = RouteChoice(
        origin_location_id=p.origin_location_id,
        destination_location_id=p.destination_location_id,
        route_definition_version=p.route_definition_version,
    )
    # A supplied berth-specific primary route replaces its unresolved berth placeholder.
    routes = list(r.alternative_routes)
    if not any(
        x.origin_location_id == primary.origin_location_id
        and x.destination_location_id == primary.destination_location_id
        for x in routes
    ):
        routes.append(primary)
    expanded: list[RouteChoice] = []
    for route in routes:
        origins = (
            (route.origin_berth_id,)
            if route.origin_berth_id
            else berth_choices(route.origin_location_id, p, catalog)
        )
        destinations = (
            (route.destination_berth_id,)
            if route.destination_berth_id
            else berth_choices(route.destination_location_id, p, catalog)
        )
        expanded.extend(
            route.model_copy(update={"origin_berth_id": a, "destination_berth_id": b})
            for a, b in product(origins, destinations)
        )
    routes = sorted(set(expanded), key=lambda x: x.model_dump_json())
    distance_cache: dict[tuple[str, str], tuple[float | None, str | None, str | None]] = {}
    port_cache: dict[tuple[str, str | None, str], PlanningFeasibilityResult] = {}

    def feasibility(
        location: str, berth: str | None, vessel: VesselInput
    ) -> PlanningFeasibilityResult:
        key = (location, berth, vessel.vessel_id)
        if key not in port_cache:
            port_cache[key] = port_feasibility(location, berth, vessel, p, catalog)
        return port_cache[key]

    result: list[VesselCandidate] = []
    for cls in sorted(p.permitted_vessel_classes):
        vessels: list[VesselInput | None] = [v for v in r.vessels if v.vessel_class == cls] or [
            None
        ]
        for v in vessels:
            for route in routes:
                for position in [v.position, *v.alternative_positions] if v else [None]:
                    if len(result) >= 4096:
                        raise ValueError("CANDIDATE_CONSTRUCTION_LIMIT: maximum 4096 candidates.")
                    reasons = []
                    total = p.total_cargo_quantity_mt
                    cap = parcel_capacity(v) if v else None
                    if p.maximum_parcel_mt and cap:
                        cap = min(cap, p.maximum_parcel_mt)
                    if cap is None:
                        reasons.append("USABLE_PARCEL_CAPACITY_REQUIRED")
                    count = math.ceil(total / cap) if cap else None
                    possible = count <= r.maximum_voyages if count else None
                    if count and p.number_of_voyages:
                        count = max(count, p.number_of_voyages.minimum)
                        possible = count <= min(r.maximum_voyages, p.number_of_voyages.maximum)
                    parcel = ParcelAnalysis(
                        usable_capacity_mt=cap,
                        cargo_carried_mt=total if possible else None,
                        unused_capacity_mt=count * cap - total if count and cap else None,
                        residual_requirement_mt=0.0 if possible else total if cap else None,
                        number_of_voyages=count,
                        parcel_efficiency=total / (count * cap) if count and cap else None,
                        can_fulfill=possible,
                    )
                    distance_key = (route.origin_location_id, route.destination_location_id)
                    if distance_key not in distance_cache:
                        distance_cache[distance_key] = distance_for(*distance_key, p, catalog)
                    distance, evidence, label = distance_cache[distance_key]
                    if distance is None:
                        reasons.append("ROUTE_EVIDENCE_REQUIRED")
                    if v:
                        a = feasibility(route.origin_location_id, route.origin_berth_id, v)
                        b = feasibility(
                            route.destination_location_id, route.destination_berth_id, v
                        )
                        severity = {F.FEASIBLE: 0, F.CONDITIONAL: 1, F.UNKNOWN: 2, F.REJECTED: 3}
                        feas = PlanningFeasibilityResult(
                            status=max((a.status, b.status), key=lambda s: severity[s]),
                            constraints=a.constraints + b.constraints,
                            conditions=a.conditions + b.conditions,
                        )
                        pos = assess_positioning(v, route.origin_location_id, p, catalog, position)
                        if not v.evidence.usable(p):
                            reasons.append("VESSEL_EVIDENCE_UNAVAILABLE")
                        if p.mode == "OPERATIONAL_DECISION_SUPPORT" and (
                            v.kind != "ACTUAL"
                            or v.evidence.assumption
                            or v.particulars is None
                            or not v.particulars.provenance.is_decision_safe
                        ):
                            reasons.append("PLANNING_PROFILE_PROHIBITED")
                    else:
                        feas = PlanningFeasibilityResult(
                            status=F.UNKNOWN,
                            constraints=(
                                ConstraintResult(
                                    name="VESSEL",
                                    status=F.UNKNOWN,
                                    reason="VESSEL_PARTICULARS_REQUIRED",
                                ),
                            ),
                            conditions=(),
                        )
                        pos = PositioningResult(status="POSITIONING_UNKNOWN")
                        reasons.append("VESSEL_PARTICULARS_REQUIRED")
                    if feas.status != F.FEASIBLE:
                        reasons.append("FEASIBILITY_" + feas.status.value)
                    if pos.status != "KNOWN":
                        reasons.append("POSITIONING_UNKNOWN")
                    turn = None
                    if (
                        v
                        and v.particulars
                        and v.particulars.speed_laden_knots
                        and distance is not None
                    ):
                        if all(
                            x is not None
                            for x in (v.loading_days, v.discharge_days, v.waiting_days)
                        ):
                            turn = (
                                distance / (24 * v.particulars.speed_laden_knots)
                                + float(v.loading_days or 0)
                                + float(v.discharge_days or 0)
                                + float(v.waiting_days or 0)
                            )
                    if turn is None:
                        reasons.append("TURNAROUND_INPUT_REQUIRED")
                    if possible is False:
                        reasons.append("PARCEL_VOYAGE_LIMIT")
                    identity = [v.vessel_id if v else cls, route, position]
                    result.append(
                        VesselCandidate(
                            candidate_id=planning_hash(identity)[:24],
                            vessel_id=v.vessel_id if v else None,
                            vessel_class=cls,
                            route=route,
                            vessel_particulars=v.particulars if v else None,
                            profile_kind=v.kind if v else "INPUT_REQUIRED",
                            feasibility=feas,
                            parcel=parcel,
                            route_distance_nm=distance,
                            route_evidence=evidence,
                            route_label=label,
                            positioning=pos,
                            turnaround_days=turn,
                            waiting_days=v.waiting_days if v else None,
                            blocked_reasons=tuple(reasons),
                            evidence=(v.evidence,) if v else (),
                        )
                    )
    return tuple(sorted(result, key=lambda c: c.candidate_id))
