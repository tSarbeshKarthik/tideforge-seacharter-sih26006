"""Offline external scope catalogue; never invents coordinates or operating limits."""

from pathlib import Path

from domain.location_scope import PlanningLocation, PlanningLocationRegistry

ROOT = Path(__file__).resolve().parents[3]
SCOPE_PATH = ROOT / "data/reference/planning/location-scope-v1.json"


def load_location_scope() -> PlanningLocationRegistry:
    return PlanningLocationRegistry.model_validate_json(SCOPE_PATH.read_bytes())


def location_for(location_id: str) -> PlanningLocation | None:
    return next(
        (item for item in load_location_scope().locations if item.location_id == location_id), None
    )


def route_is_resolved(origin: str, destination: str) -> bool:
    start, end = location_for(origin), location_for(destination)
    return bool(
        start
        and end
        and start.location_id != end.location_id
        and start.route_endpoint_resolved
        and end.route_endpoint_resolved
        and "ORIGIN" in start.roles
        and "DESTINATION" in end.roles
    )
