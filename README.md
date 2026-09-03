# TideForge

> **Smart India Hackathon 2026 — Problem SIH26006**
> Ministry of Steel, Government of India

**TideForge** is an uncertainty-aware freight procurement and vessel-chartering decision intelligence platform for Indian steel producers importing bulk commodities from overseas origins to the East Coast of India.

---

## Status: Recovery Phase A

The previous development machine was lost. This repository has been rebuilt from the established architecture specification.

**Current phase:** Foundation only — repository structure, domain models, provenance framework, FastAPI skeleton, placeholder frontend.

**Intelligence engines are not yet implemented.**

---

## Problem Statement

*"Development of an Intelligent Freight Forecasting Model for Optimized Vessel Chartering and Bulk Cargo Procurement from overseas to East Coast of India."* — SIH26006, Ministry of Steel

Indian steel manufacturers import bulk raw materials (coking coal, iron ore, limestone) via ocean freight. Freight rate volatility, vessel availability, port congestion, and weather uncertainty make procurement timing and vessel chartering decisions complex, high-stakes, and currently handled with limited analytical support.

TideForge aims to provide quantitatively-grounded, uncertainty-aware decision support.

---

## Target Decision Output (Not Yet Implemented)

```
FIX / WAIT / PARTIAL FIX
+ how much capacity
+ which vessel class
+ which port / berth
+ which contract structure
+ expected economics (cost, freight rate)
+ risk profile
+ structured justification
```

---

## Repository Structure

```
TideForge/
├── apps/
│   └── web/                    # Next.js app + preserved LandFree visual foundation
├── services/
│   └── intelligence/           # Python / FastAPI intelligence service
├── packages/
│   └── domain/                 # Shared TypeScript domain types
├── data/
│   ├── raw/                    # Ingested raw data (never modified)
│   ├── processed/              # Cleaned, structured data
│   ├── reference/              # Reference tables (port codes, vessel classes)
│   └── synthetic/              # Clearly-labelled synthetic / simulated data
├── docs/
│   ├── architecture/           # System design and overview
│   ├── data-provenance/        # Data policy and source registry
│   ├── domain/                 # Domain documentation and reference cases
│   └── decisions/              # Architecture Decision Records (ADRs)
├── scripts/                    # Utility scripts
├── tests/                      # Integration / cross-service tests
├── AGENTS.md                   # AI agent rules (read before acting)
└── README.md
```

---

## Quick Start

### Prerequisites

- Node.js ≥ 20
- npm ≥ 10
- Python 3.12+
- uv or pip

### Install

```powershell
npm install
```

### Frontend (placeholder)

```powershell
npm run dev
# → http://localhost:3000
```

### Backend (intelligence service)

```powershell
# From services/intelligence/
pip install -e ".[dev]"
uvicorn main:app --reload --host 0.0.0.0 --port 8000
# → http://localhost:8000/health
```

### Full Verification

```powershell
npm run verify
```

---

## Development Commands

| Command | Action |
|---|---|
| `npm install` | Install all workspace dependencies |
| `npm run dev` | Start Next.js dev server |
| `npm run lint` | Frontend ESLint |
| `npm run typecheck` | Frontend TypeScript check |
| `npm run build` | Frontend production build |
| `npm run py:lint` | Python Ruff lint |
| `npm run py:typecheck` | Python mypy |
| `npm run py:test` | Python pytest |
| `npm run verify` | Full verification suite |
| `npm run audit` | npm dependency security audit |

---

## Data Integrity

TideForge enforces strict data provenance rules. **See `AGENTS.md` and `docs/data-provenance/policy.md`.**

- No fabricated freight rates, port facts, or model metrics.
- Synthetic data is always explicitly labelled.
- Government/port facts require authoritative provenance.
- Unknown values remain `null`, never fake zero.

---

## Reference Case

See `docs/domain/TF-RC01.md` — Prototype Reference Case (synthetic coking coal procurement, Dalrymple Bay → East Coast India).

---

## Architecture

See `docs/architecture/system-overview.md` for the full system architecture and the separation of prediction from optimization.

---

## Frontend Design

TideForge uses **Originkit LandFree** as its fixed visual foundation. The official static
export is preserved in `apps/web/public/landfree/`; operational product surfaces remain native
Next.js code. See `docs/decisions/ADR-002-landfree-design-system.md`.

---

## License

Private repository. Competition submission under SIH2026 rules. All rights reserved by the TideForge team.

---

*TideForge — Making bulk freight procurement smarter for Indian steel.*
