"""
TideForge Intelligence Service — FastAPI Application
SIH2026 · SIH26006 · Ministry of Steel

Recovery Phase A: Skeleton only.
Intelligence engines are not yet implemented.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(
    title="TideForge Intelligence API",
    description=(
        "SIH2026 · SIH26006 · Ministry of Steel. "
        "Intelligent freight forecasting and vessel chartering decision service. "
        "Recovery Phase A — skeleton only."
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
    allow_methods=["GET"],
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

    During Recovery Phase A, all intelligence engines report as not implemented.
    """
    return HealthResponse(
        status="ok",
        service="tideforge-intelligence",
        version="0.1.0",
        phase="recovery-phase-a",
        timestamp=datetime.now(UTC).isoformat(),
        engines_implemented={
            "forecasting": False,
            "feasibility": False,
            "voyage": False,
            "simulation": False,
            "optimization": False,
            "decision": False,
        },
    )


# ── Package boundary stubs ────────────────────────────────────────────────────
# These routers establish clean API boundaries.
# No intelligence is implemented in Recovery Phase A.

_forecasting_router = APIRouter(prefix="/forecasting", tags=["Forecasting"])
_feasibility_router = APIRouter(prefix="/feasibility", tags=["Feasibility"])
_voyage_router = APIRouter(prefix="/voyage", tags=["Voyage"])
_simulation_router = APIRouter(prefix="/simulation", tags=["Simulation"])
_optimization_router = APIRouter(prefix="/optimization", tags=["Optimization"])
_decision_router = APIRouter(prefix="/decision", tags=["Decision"])
_provenance_router = APIRouter(prefix="/provenance", tags=["Provenance"])
_ports_router = APIRouter(prefix="/ports", tags=["Ports"])
_routes_router = APIRouter(prefix="/routes", tags=["Routes"])

app.include_router(_forecasting_router)
app.include_router(_feasibility_router)
app.include_router(_voyage_router)
app.include_router(_simulation_router)
app.include_router(_optimization_router)
app.include_router(_decision_router)
app.include_router(_provenance_router)
app.include_router(_ports_router)
app.include_router(_routes_router)
