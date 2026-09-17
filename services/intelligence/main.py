"""
TideForge Intelligence Service — FastAPI Application
SIH2026 · SIH26006 · Ministry of Steel

Freight ML foundation with fail-closed model serving.
"""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache

from fastapi import APIRouter, FastAPI, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.requests import Request

from decision import (
    evaluate_historical_decision_replay,
)
from decision.api_boundary import PlanningBoundary
from decision.planning_api import router as planning_router
from decision.product_api import router as product_router
from decision.serving import evaluate_serving_decision, evaluate_serving_shock
from domain.decision_intelligence import (
    CharterDecisionRequest,
    CharterDecisionResult,
    CharterShockRequest,
    CharterShockResult,
)
from domain.freight_forecasting import DatasetReadinessReport, FreightDatasetRegistry
from domain.internal_ml import ServingSelection
from domain.maritime_routes import MaritimeRouteResult, RouteDistanceRequest
from domain.ml_forecasting import (
    FreightForecastExecutionRequest,
    FreightForecastExecutionResult,
)
from domain.port_operations import (
    AuthoritativePortBerthFeasibilityRequest,
    AuthoritativePortBerthFeasibilityResult,
    AuthoritativePortSnapshot,
)
from domain.port_reference import (
    PortReferenceSnapshot,
    VesselBerthFeasibilityRequest,
    VesselBerthFeasibilityResult,
)
from domain.reference_cases import TfRc01ReferenceCaseResult
from domain.terminal_reference import (
    DbctTerminalReferenceSnapshot,
    DbctVesselCompatibilityRequest,
    DbctVesselCompatibilityResult,
    PortIdentityReference,
)
from domain.voyage_economics import VoyageEconomicsRequest, VoyageEconomicsResult
from feasibility import (
    ReferenceSelectionError,
    assess_authoritative_port_berth,
    assess_dbct_vessel_compatibility,
    assess_vessel_berth,
)
from forecasting import (
    DatasetRegistryError,
    ModelRegistryError,
    forecast_from_registry,
    load_freight_dataset_registry,
    load_model_registry,
    readiness_for_dataset,
)
from forecasting.external_api import router as external_readiness_router
from forecasting.internal_serving import select_forecast_signal
from ports import (
    SnapshotRefreshError,
    load_dbct_snapshot,
    load_snapshot,
    load_visakhapatnam_snapshot,
)
from reference_cases import load_tf_rc01_result, run_tf_rc01_decision
from routes import ScgraphMaritimeDistanceProvider
from routes.scgraph import RouteEndpointNotFoundError, RouteReferenceError
from voyage import calculate_voyage_economics

app = FastAPI(
    title="TideForge Intelligence API",
    description=(
        "SIH2026 · SIH26006 · Ministry of Steel. "
        "Intelligent freight forecasting and vessel chartering decision service. "
        "Reproducible charter decision intelligence, maritime routing, transparent "
        "voyage economics, and research-only Panamax market-regime signals."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # Next.js dev server only
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


app.add_middleware(PlanningBoundary)


# ── Health ────────────────────────────────────────────────────────────────────


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    phase: str
    timestamp: str
    engines_implemented: dict[str, bool]


@app.get(
    "/health",
    response_model=HealthResponse,
    summary="Service health check",
    tags=["Infrastructure"],
)
async def health() -> HealthResponse:
    """
    Returns service health status.

    Reports the implementation boundary of the current recovery phase.
    """
    return HealthResponse(
        status="ok",
        service="tideforge-intelligence",
        version="0.1.0",
        phase="decision-intelligence",
        timestamp=datetime.now(UTC).isoformat(),
        engines_implemented={
            "forecasting": True,
            "feasibility": True,
            "voyage": True,
            "routing": True,
            "simulation": True,
            "optimization": True,
            "decision": True,
        },
    )


# ── Package boundary stubs ────────────────────────────────────────────────────
# These routers establish clean API boundaries.
# Unimplemented engines remain isolated behind empty routers.

_forecasting_router = APIRouter(prefix="/forecasting", tags=["Forecasting"])
_feasibility_router = APIRouter(prefix="/feasibility", tags=["Feasibility"])
_voyage_router = APIRouter(prefix="/voyage", tags=["Voyage"])
_simulation_router = APIRouter(prefix="/simulation", tags=["Simulation"])
_optimization_router = APIRouter(prefix="/optimization", tags=["Optimization"])
_decision_router = APIRouter(prefix="/decision", tags=["Decision"])
_decisions_router = APIRouter(prefix="/decisions", tags=["Decision intelligence"])
_provenance_router = APIRouter(prefix="/provenance", tags=["Provenance"])
_ports_router = APIRouter(prefix="/ports", tags=["Ports"])
_routes_router = APIRouter(prefix="/routes", tags=["Routes"])
_freight_router = APIRouter(prefix="/freight", tags=["Freight data"])
_reference_cases_router = APIRouter(prefix="/reference-cases", tags=["Reference cases"])


@_decisions_router.post(
    "/charter",
    response_model=CharterDecisionResult,
    summary="Evaluate FIX, WAIT, and PARTIAL_FIX charter strategies",
)
async def charter_decision(request: CharterDecisionRequest) -> CharterDecisionResult:
    """Run deterministic bounded enumeration; no LLM participates in the decision."""
    try:
        return evaluate_serving_decision(request)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@_decisions_router.post(
    "/charter/shock",
    response_model=CharterShockResult,
    summary="Recompute a charter decision under one explicit shock overlay",
)
async def charter_decision_shock(request: CharterShockRequest) -> CharterShockResult:
    """Apply only declared scenario changes and recompute with the original seed."""
    try:
        return evaluate_serving_shock(request)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@_decisions_router.post(
    "/charter/historical-replay",
    response_model=CharterDecisionResult,
    summary="Replay a decision with a point-in-time archived Panamax regime signal",
)
async def charter_historical_replay(
    request: CharterDecisionRequest,
) -> CharterDecisionResult:
    """Load only the installed as-of snapshot; index points remain a regime signal."""
    try:
        return evaluate_historical_decision_replay(request)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@_freight_router.get("/serving-signal", response_model=ServingSelection)
async def freight_serving_signal() -> ServingSelection:
    """Explicit internal selection; official H14 /forecast contract is unchanged."""
    try:
        return select_forecast_signal(datetime.now(UTC))
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@_voyage_router.post(
    "/economics",
    response_model=VoyageEconomicsResult,
    summary="Calculate transparent implied voyage economic cost",
)
async def voyage_economics(request: VoyageEconomicsRequest) -> VoyageEconomicsResult:
    """Calculate supplied voyage inputs without market-price or route-data lookup."""
    return calculate_voyage_economics(request)


@_reference_cases_router.get(
    "/tf-rc01",
    response_model=TfRc01ReferenceCaseResult,
    summary="Get the deterministic synthetic TF-RC01 prototype result",
)
async def tf_rc01_reference_case() -> TfRc01ReferenceCaseResult:
    """Expose the checked-in prototype artifact; this endpoint is not live market data."""
    try:
        return load_tf_rc01_result()
    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated TF-RC01 prototype result is unavailable.",
        ) from exc


@_reference_cases_router.get(
    "/tf-rc01/decision",
    response_model=CharterDecisionResult,
    summary="Recompute the deterministic TF-RC01 prototype charter decision",
)
async def tf_rc01_charter_decision() -> CharterDecisionResult:
    """Expose a synthetic governed scenario, never a SAIL charter instruction."""
    try:
        return run_tf_rc01_decision()
    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated TF-RC01 decision scenario is unavailable.",
        ) from exc


@lru_cache(maxsize=1)
def _installed_maritime_provider() -> ScgraphMaritimeDistanceProvider:
    """Create one provider and reuse its verified read-only graph in process."""
    try:
        return ScgraphMaritimeDistanceProvider()
    except RouteReferenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated maritime route references are unavailable.",
        ) from exc


@_routes_router.post(
    "/maritime",
    response_model=MaritimeRouteResult,
    summary="Calculate an open-source maritime-route approximation",
)
async def maritime_route(request: RouteDistanceRequest) -> MaritimeRouteResult:
    """Route only between installed, provenance-backed maritime references."""
    try:
        return _installed_maritime_provider().distance(request)
    except RouteEndpointNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


def _installed_paradip_snapshot() -> PortReferenceSnapshot:
    try:
        return load_snapshot()
    except SnapshotRefreshError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated Paradip reference snapshot is unavailable.",
        ) from exc


def _installed_dbct_snapshot() -> DbctTerminalReferenceSnapshot:
    try:
        return load_dbct_snapshot()
    except SnapshotRefreshError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated DBCT reference snapshot is unavailable.",
        ) from exc


def _installed_authoritative_port_snapshot(port_id: str) -> AuthoritativePortSnapshot:
    """Load a configured port snapshot through a reusable registry boundary."""
    loaders = {"PORT-VISAKHAPATNAM": load_visakhapatnam_snapshot}
    loader = loaders.get(port_id)
    if loader is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown authoritative port identifier: {port_id}",
        )
    try:
        return loader()
    except SnapshotRefreshError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated authoritative port reference snapshot is unavailable.",
        ) from exc


def _installed_freight_dataset_registry() -> FreightDatasetRegistry:
    try:
        return load_freight_dataset_registry()
    except DatasetRegistryError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated freight dataset metadata registry is unavailable.",
        ) from exc


@_freight_router.get(
    "/datasets",
    response_model=FreightDatasetRegistry,
    summary="List imported freight dataset metadata and readiness",
)
async def freight_datasets() -> FreightDatasetRegistry:
    """Return metadata only; raw enterprise or licensed observations are never exposed."""
    return _installed_freight_dataset_registry()


@_freight_router.get(
    "/datasets/{dataset_id}/readiness",
    response_model=DatasetReadinessReport,
    summary="Get one imported freight dataset readiness report",
)
async def freight_dataset_readiness(dataset_id: str) -> DatasetReadinessReport:
    report = readiness_for_dataset(_installed_freight_dataset_registry(), dataset_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown freight dataset identifier: {dataset_id}",
        )
    return report


@_freight_router.post(
    "/forecast",
    response_model=FreightForecastExecutionResult,
    summary="Forecast from an installed, evaluated freight model or fail closed",
)
async def freight_forecast(
    request: FreightForecastExecutionRequest,
) -> FreightForecastExecutionResult:
    """Never train on request and never substitute synthetic or unapproved target data."""
    try:
        registry = load_model_registry()
    except ModelRegistryError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated freight model registry is unavailable.",
        ) from exc
    return forecast_from_registry(request, registry)


@_ports_router.get(
    "/paradip/berths",
    response_model=PortReferenceSnapshot,
    summary="Get the installed authoritative Paradip berth snapshot",
)
async def paradip_berths() -> PortReferenceSnapshot:
    """Return the last-known-valid repository snapshot; never fetch live HTML."""
    return _installed_paradip_snapshot()


@_ports_router.get(
    "/visakhapatnam/berths",
    response_model=AuthoritativePortSnapshot,
    summary="Get the installed authoritative Visakhapatnam berth snapshot",
)
async def visakhapatnam_berths() -> AuthoritativePortSnapshot:
    """Return the last-known-valid snapshot; never fetch live sources."""
    return _installed_authoritative_port_snapshot("PORT-VISAKHAPATNAM")


@_feasibility_router.post(
    "/vessel-berth",
    response_model=VesselBerthFeasibilityResult,
    summary="Assess one vessel against one Paradip berth",
)
async def vessel_berth_feasibility(
    request: VesselBerthFeasibilityRequest,
) -> VesselBerthFeasibilityResult:
    """Run deterministic commodity, LOA, beam, draft, and condition checks."""
    snapshot = _installed_paradip_snapshot()
    try:
        return assess_vessel_berth(request, snapshot)
    except ReferenceSelectionError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@_feasibility_router.post(
    "/port-berth",
    response_model=AuthoritativePortBerthFeasibilityResult,
    summary="Assess a vessel against a layered authoritative port berth",
)
async def authoritative_port_berth_feasibility(
    request: AuthoritativePortBerthFeasibilityRequest,
) -> AuthoritativePortBerthFeasibilityResult:
    """Evaluate current-over-static physical and contextual constraints."""
    snapshot = _installed_authoritative_port_snapshot(request.port_id)
    try:
        return assess_authoritative_port_berth(request, snapshot)
    except ReferenceSelectionError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@_ports_router.get(
    "/hay-point",
    response_model=PortIdentityReference,
    summary="Get the Port of Hay Point identity reference",
)
async def hay_point_port() -> PortIdentityReference:
    """Return the port identity without conflating it with DBCT terminal data."""
    return _installed_dbct_snapshot().port


_terminals_router = APIRouter(prefix="/terminals", tags=["Terminals"])


@_terminals_router.get(
    "/dbct",
    response_model=DbctTerminalReferenceSnapshot,
    summary="Get the installed authoritative DBCT terminal snapshot",
)
async def dbct_terminal() -> DbctTerminalReferenceSnapshot:
    """Return DBCT as a terminal nested within Port of Hay Point."""
    return _installed_dbct_snapshot()


@_feasibility_router.post(
    "/dbct-terminal",
    response_model=DbctVesselCompatibilityResult,
    summary="Assess conservative DBCT terminal/vessel compatibility",
)
async def dbct_vessel_compatibility(
    request: DbctVesselCompatibilityRequest,
) -> DbctVesselCompatibilityResult:
    snapshot = _installed_dbct_snapshot()
    try:
        return assess_dbct_vessel_compatibility(request, snapshot)
    except ReferenceSelectionError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


app.include_router(_forecasting_router)
app.include_router(_feasibility_router, prefix="/v1")
app.include_router(_voyage_router, prefix="/v1")
app.include_router(_simulation_router)
app.include_router(_optimization_router)
app.include_router(_decision_router)
app.include_router(_decisions_router, prefix="/v1")
app.include_router(_provenance_router)
app.include_router(_ports_router, prefix="/v1")
app.include_router(_terminals_router, prefix="/v1")
app.include_router(_routes_router, prefix="/v1")
app.include_router(_freight_router, prefix="/v1")
app.include_router(_reference_cases_router, prefix="/v1")
app.include_router(external_readiness_router)

app.include_router(planning_router)

app.include_router(product_router)


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Preserve typed field locations; do not echo raw inputs, custom exception contexts or paths.
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {
                    "type": e["type"],
                    "loc": e["loc"],
                    "msg": (
                        "A market index is not a geographic route freight rate."
                        if e["msg"]
                        == "Value error, A market index is not a geographic route freight rate."
                        else "Input does not satisfy the typed contract."
                    ),
                }
                for e in exc.errors()
            ]
        },
    )
