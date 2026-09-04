# Intelligence Service

## TideForge Intelligence Service — Python / FastAPI

**SIH2026 · SIH26006 · Ministry of Steel**

Recovery Phase D1: transparent deterministic voyage economics, freight-data
contracts/readiness, and authoritative port feasibility. No forecasting model
or charter optimizer is trained or served.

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
| `voyage/` | ✅ D1 | Deterministic timeline, fuel, hire, and explicit cost economics |
| `simulation/` | 🔴 Stub | Monte Carlo simulation (Phase E) |
| `optimization/` | 🔴 Stub | Portfolio optimization (Phase E) |
| `decision/` | 🔴 Stub | FIX/WAIT/PARTIAL_FIX (Phase F) |
| `provenance/` | ✅ Foundation | Source provenance and dataset lineage contracts |
| `ports/` | ✅ B3 | Authoritative PPA, VPA, and DBCT providers with safe refresh |
| `routes/` | 🟡 D1 boundary | Freight identity and distance-provider contract; no routing provider |
