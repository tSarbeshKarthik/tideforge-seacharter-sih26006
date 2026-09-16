"""Trusted local evidence adapters. No network fetching and no inferred port facts."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field

from domain.enums import FeasibilityStatus as F
from domain.external_planning import PlanningModel
from domain.maritime_routes import RouteDistanceRequest
from domain.planning_inputs import PlanningEvidence, VesselInput
from domain.planning_results import ConstraintResult, PlanningFeasibilityResult
from domain.port_operations import AuthoritativePortBerthFeasibilityRequest
from domain.port_reference import VesselBerthFeasibilityRequest
from domain.procurement import ProcurementRequest
from domain.terminal_reference import DbctVesselCompatibilityRequest
from feasibility import (
    assess_authoritative_port_berth,
    assess_dbct_vessel_compatibility,
    assess_vessel_berth,
)
from forecasting.location_scope import location_for
from ports import load_dbct_snapshot, load_snapshot, load_visakhapatnam_snapshot
from routes import ScgraphMaritimeDistanceProvider


class PortEvidence(PlanningModel):
    location_id: str
    berth_id: str
    max_loa_m: float | None = Field(default=None, gt=0)
    max_beam_m: float | None = Field(default=None, gt=0)
    max_draft_m: float | None = Field(default=None, gt=0)
    max_dwt_mt: float | None = Field(default=None, gt=0)
    commodities: tuple[str, ...]
    equipment_compatible: bool | None
    handling_rate_mt_day: float | None = Field(default=None, gt=0)
    conditions: tuple[str, ...]
    evidence: PlanningEvidence


class DistanceEvidence(PlanningModel):
    origin: str
    destination: str
    distance_nm: float = Field(gt=0)
    label: Literal["SYNTHETIC_TEST_DISTANCE", "GOVERNED_ANALYTICAL_DISTANCE"]
    provider: str
    provider_version: str
    network_version: str
    evidence: PlanningEvidence


class PlanningCatalog(PlanningModel):
    version: str = "unconfigured"
    ports: tuple[PortEvidence, ...] = ()
    distances: tuple[DistanceEvidence, ...] = ()


def installed_planning_catalog() -> PlanningCatalog:
    path = os.environ.get("TIDEFORGE_PLANNING_EVIDENCE")
    if not path:
        return PlanningCatalog()
    source = Path(path)
    if source.stat().st_size > 5_000_000:
        raise ValueError("Planning evidence exceeds size limit.")
    return PlanningCatalog.model_validate_json(source.read_bytes())


@lru_cache(maxsize=1)
def route_provider() -> ScgraphMaritimeDistanceProvider:
    return ScgraphMaritimeDistanceProvider()


def distance_for(
    origin: str, destination: str, p: ProcurementRequest, catalog: PlanningCatalog
) -> tuple[float | None, str | None, str | None]:
    if origin == destination:
        return 0.0, "SAME_KNOWN_LOCATION", "No movement required"
    supplied = [d for d in catalog.distances if d.origin == origin and d.destination == destination]
    if supplied:
        if len(supplied) != 1 or not supplied[0].evidence.usable(p):
            return None, None, None
        d = supplied[0]
        if d.label == "SYNTHETIC_TEST_DISTANCE" and p.mode == "OPERATIONAL_DECISION_SUPPORT":
            return None, None, None
        return d.distance_nm, d.evidence.reference, d.label
    try:
        route = route_provider().distance(
            RouteDistanceRequest(
                route_id=f"{origin}:{destination}",
                origin_location_id=origin,
                destination_location_id=destination,
            )
        )
        endpoints = (
            route.origin.reference.reference_point,
            route.destination.reference.reference_point,
        )
        if any(
            e is None or e.provenance.retrieved_at is None or e.provenance.retrieved_at > p.as_of
            for e in endpoints
        ):
            return None, None, None
        if route.distance and route.fingerprint:
            return float(route.distance.nautical_miles), route.fingerprint.fingerprint, route.label
    except (ValueError, OSError, RuntimeError, KeyError):
        pass
    return None, None, None


def port_feasibility(
    location: str,
    berth: str | None,
    vessel: VesselInput,
    p: ProcurementRequest,
    catalog: PlanningCatalog,
) -> PlanningFeasibilityResult:
    known = location_for(location)
    if known and known.kind in ("COUNTRY", "UNRESOLVED_AREA"):
        return PlanningFeasibilityResult(
            status=F.UNKNOWN,
            constraints=(
                ConstraintResult(
                    name="LOCATION_SEMANTICS",
                    status=F.UNKNOWN,
                    reason="RESOLVED_PORT_OR_TERMINAL_REQUIRED",
                ),
            ),
            conditions=(),
        )
    checks: list[ConstraintResult] = []
    conditions: tuple[str, ...] = ()
    particulars = vessel.particulars
    if particulars and berth:
        try:
            # Existing providers always take precedence, preserving DBCT UNKNOWN semantics.
            if location == "TERMINAL-DBCT":
                if load_dbct_snapshot().created_at > p.as_of:
                    raise ValueError("Reference unavailable at as_of.")
                dbct = assess_dbct_vessel_compatibility(
                    DbctVesselCompatibilityRequest(
                        vessel=particulars, commodity=p.commodity, berth_id=berth
                    ),
                    load_dbct_snapshot(),
                )
                return PlanningFeasibilityResult(
                    status=dbct.overall_status,
                    constraints=tuple(
                        ConstraintResult(
                            name=c.check.value,
                            status=c.status,
                            reason=c.reason,
                            evidence_reference=dbct.reference_id,
                        )
                        for c in dbct.checks
                    ),
                    conditions=tuple(c.description for c in dbct.conditions),
                )
            if location == "PORT-PARADIP":
                if load_snapshot().created_at > p.as_of:
                    raise ValueError("Reference unavailable at as_of.")
                ppa = assess_vessel_berth(
                    VesselBerthFeasibilityRequest(
                        vessel=particulars, commodity=p.commodity, berth_id=berth
                    ),
                    load_snapshot(),
                )
                return PlanningFeasibilityResult(
                    status=ppa.overall_status,
                    constraints=tuple(
                        ConstraintResult(
                            name=c.check.value,
                            status=c.status,
                            reason=c.reason,
                            evidence_reference=ppa.reference_id,
                        )
                        for c in ppa.checks
                    ),
                    conditions=tuple(c.model_dump_json() for c in ppa.conditions),
                )
            if location == "PORT-VISAKHAPATNAM":
                if load_visakhapatnam_snapshot().created_at > p.as_of:
                    raise ValueError("Reference unavailable at as_of.")
                viz = assess_authoritative_port_berth(
                    AuthoritativePortBerthFeasibilityRequest(
                        port_id=location, berth_id=berth, vessel=particulars, commodity=p.commodity
                    ),
                    load_visakhapatnam_snapshot(),
                )
                return PlanningFeasibilityResult(
                    status=viz.overall_status,
                    constraints=tuple(
                        ConstraintResult(
                            name=c.check.value,
                            status=c.status,
                            reason=c.reason,
                            evidence_reference=viz.reference_id,
                        )
                        for c in viz.checks
                    ),
                    conditions=tuple(c.model_dump_json() for c in viz.conditions),
                )
        except (ValueError, OSError, RuntimeError):
            checks.append(
                ConstraintResult(
                    name="INSTALLED_REFERENCE",
                    status=F.UNKNOWN,
                    reason="PORT_REFERENCE_UNAVAILABLE",
                )
            )
    matched = [b for b in catalog.ports if b.location_id == location and b.berth_id == berth]
    if (
        len(matched) == 1
        and particulars
        and matched[0].evidence.usable(p)
        and not checks
        and (
            p.mode != "OPERATIONAL_DECISION_SUPPORT"
            or (
                matched[0].evidence.quality == "AUTHORITATIVE"
                and not matched[0].evidence.assumption
            )
        )
    ):
        b = matched[0]
        for name, actual, limit in [
            ("LOA", particulars.loa_metres, b.max_loa_m),
            ("BEAM", particulars.beam_metres, b.max_beam_m),
            ("DRAFT", particulars.draft_laden_metres, b.max_draft_m),
            ("DWT", particulars.deadweight_tonnes, b.max_dwt_mt),
        ]:
            status = (
                F.UNKNOWN
                if actual is None or limit is None
                else (F.FEASIBLE if actual <= limit else F.REJECTED)
            )
            checks.append(
                ConstraintResult(
                    name=name,
                    status=status,
                    reason=f"{name}: supplied={actual}, limit={limit}",
                    evidence_reference=b.evidence.reference,
                )
            )
        for name, ok in [
            ("COMMODITY", p.commodity.value in b.commodities if b.commodities else None),
            ("EQUIPMENT", b.equipment_compatible),
            ("HANDLING_RATE", True if b.handling_rate_mt_day else None),
        ]:
            checks.append(
                ConstraintResult(
                    name=name,
                    status=F.UNKNOWN if ok is None else F.FEASIBLE if ok else F.REJECTED,
                    reason=f"{name} evidence={ok}",
                    evidence_reference=b.evidence.reference,
                )
            )
        conditions = b.conditions
    if not checks:
        checks.append(
            ConstraintResult(
                name="PORT_EVIDENCE", status=F.UNKNOWN, reason="PORT_OR_VESSEL_EVIDENCE_REQUIRED"
            )
        )
    severity = {F.FEASIBLE: 0, F.CONDITIONAL: 1, F.UNKNOWN: 2, F.REJECTED: 3}
    status = max((c.status for c in checks), key=lambda s: severity[s])
    if conditions and status == F.FEASIBLE:
        status = F.CONDITIONAL
    return PlanningFeasibilityResult(
        status=status, constraints=tuple(checks), conditions=conditions
    )


def berth_choices(
    location: str, p: ProcurementRequest, catalog: PlanningCatalog
) -> tuple[str | None, ...]:
    """Enumerate installed berth identities, without inferring acceptance or limits."""
    try:
        if location == "TERMINAL-DBCT":
            dbct = load_dbct_snapshot()
            return tuple(b.berth_id for b in dbct.berths) if dbct.created_at <= p.as_of else (None,)
        if location == "PORT-PARADIP":
            ppa = load_snapshot()
            return tuple(b.berth_id for b in ppa.berths) if ppa.created_at <= p.as_of else (None,)
        if location == "PORT-VISAKHAPATNAM":
            viz = load_visakhapatnam_snapshot()
            return tuple(b.berth_id for b in viz.berths) if viz.created_at <= p.as_of else (None,)
    except (ValueError, OSError, RuntimeError):
        return (None,)
    return tuple(sorted({b.berth_id for b in catalog.ports if b.location_id == location})) or (
        None,
    )
