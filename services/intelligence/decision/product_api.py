"""Product metadata and isolated readiness checks; no live source claims."""

from typing import Any

from fastapi import APIRouter

from domain.procurement import ProcurementRequest
from domain.route_rate_forecasting import RouteRateForecastRequest
from forecasting.external_api import (
    api_fixture_catalog,
    api_signals,
    procurement_readiness,
)
from forecasting.location_scope import load_location_scope
from forecasting.route_rate.registry import installed_registry
from forecasting.route_rate.runtime import forecast_route_rate

router = APIRouter(prefix="/v1/product", tags=["Product readiness"])


@router.get("/sources")
def sources() -> dict[str, Any]:
    # These are installed reference categories, not live adapter heartbeats.
    groups = [
        (
            "FREIGHT FIXTURE DATA",
            "NOT CONFIGURED",
            "Scope readiness validates installed fixtures and rights.",
        ),
        ("MARKET INDICES", "ARCHIVED", "H14 research evidence; index points are not USD/MT."),
        ("BUNKER", "EVIDENCE REQUIRED", "Supply a sourced price with date and cost scope."),
        ("COMMODITY", "EVIDENCE REQUIRED", "Operator cargo and demand inputs require provenance."),
        ("MACRO", "ARCHIVED", "Historical research only; no live macro feed."),
        (
            "PORT INFRASTRUCTURE",
            "REFERENCE DATA",
            "Partial authoritative references; not terminal clearance.",
        ),
        ("CONGESTION", "NOT CONFIGURED", "Supplied assumptions or governed observations only."),
        ("VESSEL/AIS", "NOT CONFIGURED", "Position does not establish commercial availability."),
        ("WEATHER", "NOT CONFIGURED", "Stress scenarios are not weather forecasts."),
    ]
    try:
        if api_fixture_catalog():
            groups[0] = (
                groups[0][0],
                "ARCHIVED",
                "Installed catalog; scope and rights assessed per request.",
            )
    except Exception:
        groups[0] = (groups[0][0], "UNAVAILABLE", "Configured catalog failed validation.")
    locations = [
        x.model_dump(mode="json", exclude={"reference_paths"})
        for x in load_location_scope().locations
    ]
    return {
        "locations": locations,
        "sources": [{"group": g, "status": s, "note": n} for g, s, n in groups],
        "default_mode": "OPERATIONAL_DECISION_SUPPORT",
        "live_feeds": False,
    }


@router.post("/readiness")
def product_readiness(request: ProcurementRequest) -> dict[str, Any]:
    catalog = api_fixture_catalog()
    models = installed_registry()
    signals = api_signals()
    readiness = procurement_readiness(request, catalog, models, signals)
    forecasts: list[dict[str, Any]] = []
    errors: list[str] = []
    for assessment in readiness.route_rate_assessments:
        try:
            forecast = forecast_route_rate(
                RouteRateForecastRequest.model_validate(assessment.request.model_dump()),
                models,
                catalog,
                signals,
            )
            forecasts.append(forecast.model_dump(mode="json"))
        except (ValueError, OSError, RuntimeError, ArithmeticError):
            errors.append("FORECAST_UNAVAILABLE: readiness retained; retry the forecast source.")
    return {
        "readiness": readiness.model_dump(mode="json"),
        "forecasts": forecasts,
        "errors": errors,
    }


@router.get("/schema")
def planning_schema() -> dict[str, Any]:
    from domain.planning_inputs import ProcurementPlanRequest

    return ProcurementPlanRequest.model_json_schema()
