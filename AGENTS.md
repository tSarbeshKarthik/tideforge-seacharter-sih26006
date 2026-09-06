# AGENTS.md — TideForge Repository Agent Rules

> **This file is authoritative for all AI agents, automated systems, and contributors working on TideForge.**
> Read this before taking any action on the codebase.

---

## Project Identity

| Field | Value |
|---|---|
| **Project** | TideForge |
| **Competition** | Smart India Hackathon 2026 (SIH2026) |
| **Problem Statement** | SIH26006 |
| **Sponsor Ministry** | Ministry of Steel, Government of India |
| **Team** | TideForge |
| **Goal** | National first-place solution with credible post-SIH commercialization |

**Full problem statement:**
Development of an Intelligent Freight Forecasting Model for Optimized Vessel Chartering and Bulk Cargo Procurement from overseas to the East Coast of India.

---

## Strategic Context

TideForge builds an **uncertainty-aware freight procurement and vessel-chartering decision intelligence platform**. The target final decision output is:

```
FIX / WAIT / PARTIAL FIX
+ how much capacity
+ which vessel class
+ which port / berth
+ which contract structure
+ expected economics (cost / freight rate)
+ risk profile
+ structured justification
```

The platform serves Indian steel producers importing bulk commodities (coking coal, iron ore pellets, limestone) from overseas origins (primarily Australia, South Africa, Brazil) to East Coast Indian ports (Paradip, Visakhapatnam, Kamarajar/Ennore).

**India-benefit relevance** that must be maintained:
- Freight cost efficiency for Indian steel manufacturers
- Supply chain resilience and continuity assurance
- Foreign-exchange efficiency
- Maritime and industrial competitiveness on the global stage

---

## Non-Negotiable Data Rules

These rules are **absolute**. No agent may override them.

| # | Rule |
|---|---|
| DR-1 | **Never invent real-world operational data.** |
| DR-2 | **Never fabricate freight rates** (Baltic indices, port tariffs, charter party rates). |
| DR-3 | **Never fabricate model accuracy metrics** (RMSE, MAPE, etc.). |
| DR-4 | **Never fabricate savings or economic projections**. |
| DR-5 | **Never fabricate citations** — if a source cannot be verified, leave the field unknown. |
| DR-6 | **Synthetic data must always be explicitly labelled synthetic** in code, docs, and UI. |
| DR-7 | **Government and port operational facts require authoritative provenance** (Ministry, AAI, VCTPL, etc.). |
| DR-8 | **Unknown values must remain `null`/unknown** — never substitute a fake zero or placeholder number. |
| DR-9 | **Quantitative decisions must come from quantitative engines**, not LLM intuition or text generation. |
| DR-10 | **Prediction and optimization are separate systems** — the forecasting engine never decides; the optimizer never forecasts. |

### Forecast Evidence Integrity

- No model accuracy may be reported without a completed, reproducible,
  out-of-sample backtest.
- Never fabricate MAE, MAPE, RMSE, quantile loss, interval coverage, confidence,
  or calibration claims.
- Synthetic backtests must be labelled synthetic and must never be presented as
  real-market performance.
- Freight measures and units must not be mixed or silently converted. Any future
  conversion requires a versioned methodology and explicit lineage.
- Freight forecasting evaluation must use chronological or walk-forward splits;
  random train/test splitting is prohibited.
- ML is never assumed superior to persistence; promotion requires measured out-of-sample evidence.
- Final chronological test data cannot guide tuning or model selection.
- Market-index forecasts are not route freight rates, and no implicit index-to-USD/MT
  conversion is permitted.
- Monthly macro features require explicit point-in-time availability timestamps.
- External source mappings must use validated labels and schemas, not unchecked positions.
- Continuous freight regression must not be described with a generic "accuracy percentage."
- Data-rights limitations must propagate into evaluation artifacts and forecast outputs.
- Synthetic or research-only performance must never be presented as enterprise or SAIL evidence.

### Voyage Economics Integrity

- Calculated voyage operating cost is not automatically a quoted or forecast
  market freight rate and must never be labelled as one.
- Missing cost lines are unknown, not zero; totals require explicit completeness.
- Vessel fuel consumption must not be inferred from vessel class without an
  explicit approved estimation model.
- Port tariffs and charges require provenance.
- Foreign-exchange conversion requires an explicit sourced rate, rate date, and
  conversion direction; deterministic calculations never fetch live FX silently.
- Scenario assumptions must remain distinguishable from observed facts.
- Voyage economics must preserve and must never override port feasibility.
- TF-RC01 scenario economics are not historical or live market evidence.
- Synthetic reference vessels never receive real IMO numbers.
- Demo scenario values must remain visibly labelled as assumptions.
- No scenario result may be advertised as verified savings.

---

## Architecture Rules

### Separation of Concerns

```
Forecasting Engine ──→ probabilistic freight distributions
                              │
                              ▼
                    Optimizer / Decision Engine ──→ FIX / WAIT / PARTIAL_FIX
```

- The forecasting engine produces **probability distributions** only.
- The optimizer consumes those distributions and applies **stated risk preferences**.
- They communicate through a **well-defined API boundary** (domain models).
- No component may short-circuit this pipeline by returning a decision from a model input directly.

### Determinism and Reproducibility

- All pipelines must be deterministic given the same seed, data, and parameters.
- Stochastic components (Monte Carlo, bootstrap) must accept and record a `random_seed`.
- Pipeline runs must be logged to the Decision Ledger with enough information to reproduce.

### Testing Requirements

- Every intelligence component (forecasting, feasibility, voyage, optimization, decision) **must have tests**.
- Tests must cover edge cases: boundary conditions, invalid inputs, extreme values.
- Synthetic data used in tests must be clearly marked.
- CI must pass before any merge to `main`.

### Scope Discipline

- Avoid unnecessary infrastructure; add only what the current phase requires.

---

## Frontend Design System

**TideForge uses Originkit LandFree as its fixed frontend design foundation.**

- Preserve and extend LandFree's dark, high-contrast visual system; do not casually replace it.
- Do not manually recreate LandFree while the official extracted source exists.
- Do **not** introduce alternative UI frameworks or design systems without explicit team approval and an ADR.
- Keep generated/static visual code separate from intelligence architecture and business logic.
- Implement operational product surfaces as maintainable native Next.js routes and components.
- The static marketing foundation lives in `apps/web/public/landfree/`.
- The current decision is documented in `docs/decisions/ADR-002-landfree-design-system.md`.

> **Architecture boundary:** LandFree controls visual language only. Forecasting, feasibility,
> voyage, simulation, optimization, provenance, and decision architecture remain native systems.

---

## Security Rules

| Rule | Detail |
|---|---|
| No secrets in code | API keys, tokens, credentials must use environment variables only |
| No secrets in git | Never commit `.env` files, PEM keys, or credential files |
| Safe validation | All API inputs must be validated via Pydantic v2 models before processing |
| No arbitrary exec | No `eval()`, `exec()`, `os.system()` on untrusted input |
| No force push | Never `git push --force` to `main` — history is permanent |
| Dependency audit | Run `npm audit` on any dependency change; address `moderate`+ findings |

---

## Git Rules

- Branch from `main` for all feature work.
- Commit message format: `type(scope): short description` (conventional commits).
- Every successful build/recovery commit **must be pushed** to `origin` (GitHub).
- No destructive git operations (`--force`, `--delete` on shared branches) without team consensus.
- All commits must have a clear scope and rationale.

**Remote:** `https://github.com/PSR2008/TideForge.git`

---

## Development Commands

Run these from the repository root. All must pass before merging.

```powershell
# Install all dependencies
npm install

# Frontend development server
npm run dev

# Frontend lint
npm run lint

# Frontend type check
npm run typecheck

# Frontend production build
npm run build

# Python lint (Ruff)
npm run py:lint

# Python type check (mypy)
npm run py:typecheck

# Python tests (pytest)
npm run py:test

# Full verification (lint + typecheck + build + py checks)
npm run verify

# Dependency security audit
npm run audit
```

---

## Recovery Phase Status

**Phase A (complete):** Foundation rebuild — repository structure, domain models, provenance framework, API skeleton, placeholder frontend.

**Phase B (complete):** LandFree foundation plus authoritative Paradip,
Visakhapatnam, and DBCT/Hay Point reference ingestion and feasibility.

**Phase C (research evaluation complete):** Freight contracts, source-specific
ingestion, point-in-time features, chronological evaluation, gradient boosting,
quantile support, and fail-closed API integration exist. The CC BY 4.0 Mendeley
Panamax-index dataset at DOI 10.17632/t76ckh2ygg.1 is installed for
`RESEARCH_EVALUATION_ONLY`. Its frozen ML candidates lost to their strongest
baselines (`BASELINE_WINNER`). The artifact is not SAIL, enterprise,
route-freight, or licensed Baltic production evidence.

**Phase D (complete):** Transparent voyage economics, existing berth
feasibility, reproducible open-source maritime-route approximation, and the
deterministic synthetic TF-RC01 reference calculation.

**Decision intelligence (current):** Explicit Monte Carlo assumptions,
common-random-number strategy comparison, bounded charter portfolio search,
CVaR95, Cost of Waiting, FIX/WAIT/PARTIAL_FIX, deterministic explanation,
historical market-regime replay, and shock overlays are implemented.

**Phase G:** Decision Ledger, full UI integration, SIH presentation preparation.

---

## Provenance Hierarchy

When citing data sources, use these quality classes (from `packages/domain`):

| Class | Meaning |
|---|---|
| `AUTHORITATIVE` | Official government source (MoS, VCTPL, VOPAK, Port Authority) |
| `PUBLIC_THIRD_PARTY` | Reputable public source (Baltic Exchange, UNCTAD, World Bank) |
| `LICENSED` | Commercially licensed data (Clarksons, Drewry, etc.) |
| `ENTERPRISE` | Internal operational data from a partner enterprise |
| `SYNTHETIC` | Generated / simulated data — always labelled |
| `UNKNOWN` | Provenance not established — must not drive decisions |

**Synthetic data must never reach production decision outputs.**

### Decision Intelligence Rules

1. Forecast index points are never route freight rates.
2. Decision recommendations must come from quantitative evaluation.
3. Strategy comparisons must use the same simulated futures.
4. Scenario distributions remain labelled assumptions unless calibrated.
5. CVaR definitions and every objective weight must remain visible.
6. A `REJECTED` voyage cannot win a strategy search.
7. Scenario-estimated impact is not verified realized savings.
8. No LLM may generate or override a quantitative decision.
9. Historical replay must preserve as-of data boundaries.
10. Never call an SIH demo recommendation an actual SAIL charter instruction.

### Maritime Routing Rules

1. Open-source route results are maritime-route approximations unless independently validated.
2. Never describe TideForge routes as certified navigational passage plans.
3. Never silently replace a missing maritime route with geodesic distance.
4. Route provider, provider version, and network version must be recorded.
5. Port and terminal endpoint coordinates require provenance.
6. Route-approximation status must survive into voyage economics and optimization.
7. A future licensed or enterprise distance source may replace or validate the provider without redesigning the economics engine.
8. Pilot boarding, berth, port-centre, and generic maritime references are different location semantics and must not be conflated.
9. Do not derive approximate pilot coordinates from prose unless the value is explicitly encoded as a derived approximation and approved.

> TideForge route distances generated from the open-source routing graph are
> analytical approximations for procurement/voyage-economics modelling and are
> not certified navigational routes or passage plans.

---

## Reference Case

See `docs/domain/TF-RC01.md` for the prototype reference case (synthetic, coking coal procurement, Dalrymple Bay → East Coast India).

---

*Last updated: charter decision intelligence — 2026-09-05*
*Authoritative for all agents until superseded by a team ADR.*
