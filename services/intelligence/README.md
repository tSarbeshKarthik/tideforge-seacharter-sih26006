# Intelligence Service

## TideForge Intelligence Service — Python / FastAPI

**SIH2026 · SIH26006 · Ministry of Steel**

Recovery Phase C1: production-grade freight observation/forecast contracts,
dataset lineage/readiness, and the existing authoritative port feasibility.
No forecasting model is trained or served.

### Setup

```powershell
# From this directory
pip install fastapi pydantic "uvicorn[standard]" pytest pytest-asyncio httpx ruff mypy anyio

# Run server
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Lint
ruff check .

# Type check
mypy .

# Tests
pytest tests/ -v
```

### Package Boundaries

| Package | Status | Description |
|---|---|---|
| `domain/` | ✅ Implemented | Pydantic domain models |
| `forecasting/` | 🟡 C1 contracts | Data providers, readiness, chronology, and forecast boundary; no model |
| `feasibility/` | ✅ B3 | Deterministic Paradip and Visakhapatnam vessel/berth feasibility |
| `voyage/` | 🔴 Stub | Voyage economics (Phase D) |
| `simulation/` | 🔴 Stub | Monte Carlo simulation (Phase E) |
| `optimization/` | 🔴 Stub | Portfolio optimization (Phase E) |
| `decision/` | 🔴 Stub | FIX/WAIT/PARTIAL_FIX (Phase F) |
| `provenance/` | ✅ Foundation | Source provenance and dataset lineage contracts |
| `ports/` | ✅ B3 | Authoritative PPA, VPA, and DBCT providers with safe refresh |
| `routes/` | 🟡 C1 identity | Freight route identity only; no maritime routing |
