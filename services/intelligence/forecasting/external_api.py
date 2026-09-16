"""Additive typed v1 endpoints; callers supply scope, not trusted training evidence."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from domain.procurement import ProcurementReadinessResponse, ProcurementRequest
from domain.route_rate import RouteRateReadinessRequest, RouteRateReadinessResponse
from domain.route_rate_forecasting import (
    RouteRateForecastRequest,
    RouteRateForecastResult,
    SignalObservation,
)
from forecasting.procurement_readiness import assess_procurement_readiness
from forecasting.route_rate.registry import LoadedRegistry, installed_registry
from forecasting.route_rate.runtime import (
    forecast_route_rate,
    integrate_procurement_models,
    integrated_readiness,
)
from forecasting.route_rate.source_io import installed_signals
from forecasting.route_rate_readiness import (
    FixtureDataset,
    installed_fixture_catalog,
)

router = APIRouter(prefix="/v1", tags=["External planning readiness"])


def api_fixture_catalog() -> tuple[FixtureDataset, ...]:
    try:
        return installed_fixture_catalog()
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail={"reason": "INVALID_FIXTURE_SOURCE"}) from exc


def api_signals() -> tuple[SignalObservation, ...]:
    try:
        return installed_signals()
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail={"reason": "INVALID_FEATURE_SOURCE"}) from exc


Forecaster = Callable[
    [
        RouteRateForecastRequest,
        LoadedRegistry,
        tuple[FixtureDataset, ...],
        tuple[SignalObservation, ...],
    ],
    RouteRateForecastResult,
]


def production_forecaster() -> Forecaster:
    return forecast_route_rate


Catalog = Annotated[tuple[FixtureDataset, ...], Depends(api_fixture_catalog)]
Models = Annotated[LoadedRegistry, Depends(installed_registry)]
Signals = Annotated[tuple[SignalObservation, ...], Depends(api_signals)]
Service = Annotated[Forecaster, Depends(production_forecaster)]


@router.post("/freight/route-rate/readiness", response_model=RouteRateReadinessResponse)
def route_rate_readiness(
    request: RouteRateReadinessRequest,
    catalog: Catalog,
    models: Models,
    signals: Signals,
) -> RouteRateReadinessResponse:
    return integrated_readiness(
        RouteRateForecastRequest.model_validate(request.model_dump()), models, catalog, signals
    )


@router.post("/procurement/readiness", response_model=ProcurementReadinessResponse)
def procurement_readiness(
    request: ProcurementRequest,
    catalog: Catalog,
    models: Models,
    signals: Signals,
) -> ProcurementReadinessResponse:
    return integrate_procurement_models(
        assess_procurement_readiness(request, catalog), models, catalog, signals
    )


@router.post("/freight/route-rate/forecast", response_model=RouteRateForecastResult)
def route_rate_forecast(
    request: RouteRateForecastRequest,
    catalog: Catalog,
    models: Models,
    signals: Signals,
    service: Service,
) -> RouteRateForecastResult:
    return service(request, models, catalog, signals)
