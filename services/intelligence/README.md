# Intelligence Service

## TideForge Intelligence Service — Python / FastAPI

**SIH2026 · SIH26006 · Ministry of Steel**

Recovery Phase D3: reproducible open-source maritime-route approximations,
transparent deterministic voyage economics, freight-data contracts/readiness,
authoritative port feasibility, and the explicitly synthetic TF-RC01 reference
calculation. No forecasting model, charter optimizer, or navigational service is
trained or served.

### Setup

```powershell
# From this directory
pip install fastapi pydantic "uvicorn[standard]" pytest pytest-asyncio httpx ruff mypy anyio

# Install the reviewed route dependency (pure-Python build on Windows)
$env:SKBUILD_CMAKE_ARGS = "-DSKIP_CPP_BUILD=ON"
pip install -r requirements-routing.lock

# Explicitly provision the immutable checksum-verified Marnet graph
npm run py:provision:maritime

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
| `forecasting/` | 🟡 Research evidence | Governed ingestion, chronology, evaluation, and checksum-verified historical PI artifact; baseline won |
| `feasibility/` | ✅ B3 | Deterministic Paradip and Visakhapatnam vessel/berth feasibility |
| `voyage/` | ✅ D1 | Deterministic timeline, fuel, hire, and explicit cost economics |
| `simulation/` | 🔴 Stub | Monte Carlo simulation (Phase E) |
| `optimization/` | 🔴 Stub | Portfolio optimization (Phase E) |
| `decision/` | 🔴 Stub | FIX/WAIT/PARTIAL_FIX (Phase F) |
| `provenance/` | ✅ Foundation | Source provenance and dataset lineage contracts |
| `ports/` | ✅ B3 | Authoritative PPA, VPA, and DBCT providers with safe refresh |
| `routes/` | ✅ D2 | Offline checksum-pinned SCGraph/Marnet analytical routing |
| `reference_cases/` | ✅ D3 | Feasibility-first deterministic synthetic TF-RC01 orchestration |

`GET /v1/reference-cases/tf-rc01` serves the checked-in prototype result. It is
not live data and exposes no market freight rate.
