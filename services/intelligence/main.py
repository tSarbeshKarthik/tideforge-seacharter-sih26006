"""
TideForge Intelligence Service — FastAPI Application
SIH2026 · SIH26006 · Ministry of Steel

Recovery Phase B1: authoritative Paradip reference and deterministic feasibility.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from domain.port_reference import (
    PortReferenceSnapshot,
    VesselBerthFeasibilityRequest,
    VesselBerthFeasibilityResult,
)
from feasibility import ReferenceSelectionError, assess_vessel_berth
from ports import SnapshotRefreshError, load_snapshot

app = FastAPI(
    title="TideForge Intelligence API",
    description=(
        "SIH2026 · SIH26006 · Ministry of Steel. "
        "Intelligent freight forecasting and vessel chartering decision service. "
        "Recovery Phase B1 — authoritative Paradip berth feasibility."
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
        phase="recovery-phase-b1",
        timestamp=datetime.now(UTC).isoformat(),
        engines_implemented={
            "forecasting": False,
            "feasibility": True,
            "voyage": False,
            "simulation": False,
            "optimization": False,
            "decision": False,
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
_provenance_router = APIRouter(prefix="/provenance", tags=["Provenance"])
_ports_router = APIRouter(prefix="/ports", tags=["Ports"])
_routes_router = APIRouter(prefix="/routes", tags=["Routes"])


def _installed_paradip_snapshot() -> PortReferenceSnapshot:
    try:
        return load_snapshot()
    except SnapshotRefreshError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validated Paradip reference snapshot is unavailable.",
        ) from exc


@_ports_router.get(
    "/paradip/berths",
    response_model=PortReferenceSnapshot,
    summary="Get the installed authoritative Paradip berth snapshot",
)
async def paradip_berths() -> PortReferenceSnapshot:
    """Return the last-known-valid repository snapshot; never fetch live HTML."""
    return _installed_paradip_snapshot()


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

app.include_router(_forecasting_router)
app.include_router(_feasibility_router, prefix="/v1")
app.include_router(_voyage_router)
app.include_router(_simulation_router)
app.include_router(_optimization_router)
app.include_router(_decision_router)
app.include_router(_provenance_router)
app.include_router(_ports_router, prefix="/v1")
app.include_router(_routes_router)
