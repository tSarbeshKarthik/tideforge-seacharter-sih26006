"""Additive typed v1 endpoints; callers supply scope, not trusted training evidence."""

from typing import Annotated

from fastapi import APIRouter, Depends

from domain.procurement import ProcurementReadinessResponse, ProcurementRequest
from domain.route_rate import RouteRateReadinessRequest, RouteRateReadinessResponse
from forecasting.procurement_readiness import assess_procurement_readiness
from forecasting.route_rate_readiness import (
    FixtureDataset,
    assess_route_rate_readiness,
    installed_fixture_catalog,
)

router = APIRouter(prefix="/v1", tags=["External planning readiness"])
Catalog = Annotated[tuple[FixtureDataset, ...], Depends(installed_fixture_catalog)]


@router.post("/freight/route-rate/readiness", response_model=RouteRateReadinessResponse)
def route_rate_readiness(
    request: RouteRateReadinessRequest,
    catalog: Catalog,
) -> RouteRateReadinessResponse:
    return assess_route_rate_readiness(request, catalog)


@router.post("/procurement/readiness", response_model=ProcurementReadinessResponse)
def procurement_readiness(
    request: ProcurementRequest,
    catalog: Catalog,
) -> ProcurementReadinessResponse:
    return assess_procurement_readiness(request, catalog)
