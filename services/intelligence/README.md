# Intelligence Service

## TideForge Intelligence Service — Python / FastAPI

**SIH2026 · SIH26006 · Ministry of Steel**

Recovery Phase B1: authoritative Paradip berth reference and deterministic
vessel-to-berth feasibility.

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
| `forecasting/` | 🔴 Stub | Probabilistic freight forecasting (Phase C) |
| `feasibility/` | ✅ B1 | Deterministic Paradip vessel/berth feasibility |
| `voyage/` | 🔴 Stub | Voyage economics (Phase D) |
| `simulation/` | 🔴 Stub | Monte Carlo simulation (Phase E) |
| `optimization/` | 🔴 Stub | Portfolio optimization (Phase E) |
| `decision/` | 🔴 Stub | FIX/WAIT/PARTIAL_FIX (Phase F) |
| `provenance/` | 🔴 Stub | Provenance registry (Phase B) |
| `ports/` | ✅ B1 | Authoritative PPA provider and safe snapshot refresh |
| `routes/` | 🔴 Stub | Maritime routes (Phase D) |
