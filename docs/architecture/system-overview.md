# TideForge System Architecture Overview

> **SIH2026 · SIH26006 · Ministry of Steel**
> *Decision intelligence — reproducible scenario evaluation and bounded optimization*

---

## Executive Summary

TideForge is an uncertainty-aware freight procurement and vessel-chartering decision intelligence platform for Indian steel manufacturers importing bulk commodities via ocean freight.

The platform takes a structured **Procurement Requirement** as input and produces a structured **FIX / WAIT / PARTIAL_FIX decision** as output, with full quantitative justification, economics, and risk attribution.

---

## Implementation Status

| Component | Status | Phase |
|---|---|---|
| Domain Models | ✅ Implemented | Phase A |
| Provenance Framework | ✅ Implemented | Phase A |
| API Skeleton (GET /health) | ✅ Implemented | Phase A |
| Native Next.js Application Shell | ✅ Implemented | Phase A |
| Originkit LandFree Visual Foundation | ✅ Integrated | Phase B |
| Authoritative Port Data Ingestion | ✅ Implemented for current references | Phase B |
| Freight research forecasting | ✅ Historical PI evaluation installed; baseline won | Phase C |
| Voyage Economics Engine | ✅ Implemented | Phase D1 |
| Maritime Routing Provider | ✅ Analytical approximation implemented | Phase D2 |
| TF-RC01 Reference Case | ✅ Synthetic feasibility-first calculation | Phase D3 |
| Berth Feasibility Engine | ✅ Implemented for current references | Phase B–D |
| Monte Carlo Simulation | ✅ Explicit prototype assumptions | Decision intelligence |
| Portfolio Optimization | ✅ Bounded deterministic enumeration | Decision intelligence |
| FIX/WAIT/PARTIAL_FIX Decision | ✅ Implemented | Decision intelligence |
| Explainability Layer | ✅ Deterministic factors | Decision intelligence |
| Decision Ledger | 🟡 Snapshot emitted; persistence remains | Decision intelligence |
| Native Operational UI | 🔴 Not implemented | Phase G |

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                    TideForge Decision Pipeline                   │
└─────────────────────────────────────────────────────────────────┘

  ┌──────────────────────────┐
  │  Procurement Requirement │  ← Steel plant input
  │  (commodity, volume,     │    (real-world or simulation)
  │   laycan, risk profile)  │
  └──────────┬───────────────┘
             │
             ▼
  ┌──────────────────────────────────────────────────────────┐
  │                   Data Intelligence Layer                 │
  │  ┌─────────────────┐    ┌──────────────────────────────┐ │
  │  │  Market Data    │    │  Port / Vessel / Route Data  │ │
  │  │  (Baltic Idx,   │    │  (VCTPL, Port Authorities,   │ │
  │  │  Broker rates,  │    │  IMO registry, DBCT)         │ │
  │  │  Futures)       │    │                              │ │
  │  │  [provenance]   │    │  [authoritative provenance]  │ │
  │  └─────────────────┘    └──────────────────────────────┘ │
  └──────────────────────────────────────────────────────────┘
             │                              │
             ▼                              ▼
  ┌──────────────────┐         ┌────────────────────────────┐
  │  FORECASTING     │         │  FEASIBILITY               │
  │  ENGINE          │         │  ENGINE                    │
  │                  │         │                            │
  │  Probabilistic   │         │  Port / Berth / Vessel     │
  │  freight rate    │         │  constraint checking       │
  │  distributions   │         │  (draft, LOA, DWT)         │
  │  (p10→p90)       │         │                            │
  │  [Phase C]       │         │  [Phase D]                 │
  └────────┬─────────┘         └──────────┬─────────────────┘
           │                              │
           ▼                              ▼
  ┌────────────────────────────────────────────────────────────┐
  │                  VOYAGE ECONOMICS ENGINE                    │
  │           (fuel, port dues, canal, total freight)           │
  │                        [Phase D]                            │
  └──────────────────────────────┬─────────────────────────────┘
                                 │
                                 ▼
  ┌────────────────────────────────────────────────────────────┐
  │           COUNTERFACTUAL SCENARIO SIMULATION               │
  │        Monte Carlo over freight & voyage distributions      │
  │                        [Phase E]                            │
  └──────────────────────────────┬─────────────────────────────┘
                                 │
                                 ▼
  ┌────────────────────────────────────────────────────────────┐
  │           RISK-AWARE PORTFOLIO OPTIMIZATION                │
  │    Optimize charter portfolio given risk profile            │
  │    Input: forecast distributions + feasibility + economics  │
  │    Output: optimal volume allocation × contract structures  │
  │                        [Phase E]                            │
  └──────────────────────────────┬─────────────────────────────┘
                                 │
                                 ▼
  ┌────────────────────────────────────────────────────────────┐
  │                DECISION ENGINE                             │
  │         FIX / WAIT / PARTIAL_FIX                           │
  │         + recommended volume                               │
  │         + vessel class                                     │
  │         + port / berth                                     │
  │         + contract structure                               │
  │         + expected economics                               │
  │         + risk attribution                                 │
  │                        [Phase F]                            │
  └──────────────────────────────┬─────────────────────────────┘
                                 │
                                 ▼
  ┌────────────────────────────────────────────────────────────┐
  │                EXPLAINABILITY LAYER                        │
  │   Structured rationale from quantitative engine outputs    │
  │   NOT generated by LLM                                    │
  │                        [Phase F]                            │
  └──────────────────────────────┬─────────────────────────────┘
                                 │
                                 ▼
  ┌────────────────────────────────────────────────────────────┐
  │                    DECISION LEDGER                         │
  │   Immutable append-only audit log                          │
  │   Links: Requirement → Decision → Actual Outcome           │
  │   Enables model evaluation and continuous improvement      │
  │                        [Phase F/G]                          │
  └────────────────────────────────────────────────────────────┘
```

---

## Separation of Prediction and Optimization

**This is a non-negotiable architectural constraint (see ADR-001).**

```
Forecasting Engine ──produces──→ ForecastDistribution (p10, p25, p50, p75, p90)
                                          │
                                          │  consumed by
                                          ▼
                            Optimization Engine ──produces──→ Charter Portfolio
                                                                      │
                                                                      │ consumed by
                                                                      ▼
                                                             Decision Engine ──→ FIX / WAIT
```

- The forecasting engine **knows nothing** about what the optimizer will do with its distributions.
- The optimizer **knows nothing** about the internal workings of the forecasting engine.
- They communicate only via `ForecastDistribution` domain objects.
- This separation enables independent testing, validation, and evolution of each system.

The installed historical PI artifact is a separate
`FREIGHT_MARKET_REGIME_SIGNAL` in `INDEX_POINTS`, not a route
`ForecastDistribution` in USD/MT. An explicit, capped policy mapping may affect
scenario direction, but never converts index points into a route rate.

---

## Service Boundaries

### Intelligence Service (`services/intelligence/`)

FastAPI application exposing:

| Package | Responsibility | Status |
|---|---|---|
| `forecasting/` | Research PI ingestion/evaluation and archived-holdout probabilistic execution | Phase C |
| `feasibility/` | Port/berth/vessel constraint checking | Implemented for current references |
| `voyage/` | Deterministic transparent voyage economics | Phase D1 implemented |
| `routes/` | Checksum-pinned offline analytical maritime routing | Phase D2 implemented |
| `reference_cases/` | Synthetic voyage and decision reference orchestration | Implemented |
| `decision/` | Scenario simulation, enumeration, shocks, replay and explanations | Implemented |
| `provenance/` | Data provenance contracts | Foundation implemented |
| `ports/` | Authoritative port and terminal reference providers | Current references implemented |
| `domain/` | Shared domain models | Phase A ✅ |

### Web Application (`apps/web/`)

Next.js App Router frontend.

**Current state:** LandFree static visual foundation integrated at `/landfree/index.html`, with
the Next.js root redirecting to that entry point.
**Visual foundation:** the preserved Originkit LandFree static export provides typography,
spacing, accent palette, cards, spatial motifs, and motion principles.

**Operational application:** maintainable native Next.js routes and components. Operational
screens may reuse LandFree's visual language but must not depend on generated static HTML for
business logic.

---

## Data Flow Principles

1. **Provenance is first-class.** Every data point carries a `Provenance` record.
2. **Synthetic data is clearly marked.** `is_synthetic=True` propagates through computations.
3. **Unknown stays unknown.** Null facts are never replaced with fake zeroes.
4. **Decisions require decision-safe data.** `provenance.is_decision_safe` gates final outputs.
5. **Pipelines are deterministic.** Random seeds are recorded for reproducibility.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 App Router, TypeScript strict, Tailwind CSS 4 |
| Intelligence API | FastAPI, Pydantic v2, Python 3.12 |
| Forecasting | Frozen scikit-learn research artifact; baseline won final holdout |
| Optimization | Vectorized NumPy plus bounded exhaustive enumeration |
| Data storage (planned) | To be determined in Phase B |

---

## Related Documents

- [ADR-001: Prediction–Optimization Separation](../decisions/ADR-001-prediction-optimization-separation.md)
- [ADR-002: LandFree Design Foundation](../decisions/ADR-002-landfree-design-system.md)
- [Data Provenance Policy](../data-provenance/policy.md)
- [Reference Case TF-RC01](../domain/TF-RC01.md)
- [Decision Intelligence Methodology](../methodology/decision-intelligence.md)

---

*Architecture last updated: Decision intelligence — 2026-09-05*
