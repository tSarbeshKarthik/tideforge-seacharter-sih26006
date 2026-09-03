# ADR-001: Prediction and Optimization Are Separate Systems

**Status:** Accepted
**Date:** 2026-09-04
**Deciders:** TideForge Team
**Competition:** SIH2026 · SIH26006

---

## Context

TideForge must produce a `FIX / WAIT / PARTIAL_FIX` chartering recommendation from a `ProcurementRequirement`.

A naive architecture might use a single "intelligence" model that takes the requirement as input and outputs a decision directly. This is tempting but architecturally fragile and analytically invalid.

The challenge involves:
- **Uncertainty**: freight rates are volatile and inherently uncertain.
- **Optimization under uncertainty**: the right decision depends on the full probability distribution of future rates, not just the expected value.
- **Separable concerns**: forecasting what will happen versus deciding what to do given what might happen are fundamentally different problems with different data, different methods, and different validation criteria.

---

## Decision

**The forecasting engine and the optimization engine are permanently separate systems.**

They communicate only through the `ForecastDistribution` domain object.

```
Forecasting Engine → ForecastDistribution → Optimizer → CharterDecision
```

### What this means concretely

| Forbidden | Rationale |
|---|---|
| Forecasting engine outputs a recommendation | Forecasting is about *what will happen*, not *what to do* |
| Optimizer modifies or overrides forecasts | Optimizer is a consumer, not a producer, of distributions |
| LLM generates freight rate forecasts | LLMs produce plausible text, not calibrated probability distributions |
| LLM generates chartering decisions | Decisions must be traceable to quantitative inputs |
| Rule of thumb substitutes for either engine | Not traceable, not calibrated, not improvable |

---

## Consequences

### Positive

- **Independent validation**: each system can be tested, evaluated, and improved independently.
- **Calibration**: the forecasting model can be evaluated on probabilistic scoring rules (CRPS, coverage) independently of the optimizer.
- **Reproducibility**: given the same forecast distribution and optimization parameters, the decision is deterministic.
- **Auditability**: every decision can be traced back to a specific forecast distribution and optimizer run.
- **Modularity**: forecasting models can be swapped (e.g., from ARIMA to gradient boosting) without touching the optimizer.

### Negative (accepted trade-offs)

- More implementation work to define the interface between the two systems.
- Domain objects must be rich enough to carry the full distribution, not just a point estimate.

---

## Implementation Notes

- `ForecastDistribution` carries `p10`, `p25`, `p50`, `p75`, `p90` percentiles.
- `ForecastDistribution` carries `model_id` and `random_seed` for reproducibility.
- `CharterDecision` carries `optimizer_version` and `random_seed` for reproducibility.
- Both systems write to the `DecisionLedger` via separate ledger entries.

---

## Supersession

This ADR may only be superseded by a new ADR with explicit team consensus. Convenience merging of the two systems to simplify implementation is not an acceptable reason for supersession.
