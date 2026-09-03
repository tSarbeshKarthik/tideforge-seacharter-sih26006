# Synthetic Data — TideForge

> ⚠️ **ALL DATA IN THIS DIRECTORY IS SYNTHETIC.**

---

## Purpose

This directory contains data that has been **generated, simulated, or synthesised** for:
- Development and testing of TideForge engines
- Demonstration of the TideForge pipeline
- Unit and integration test fixtures

**Synthetic data must never be used in live chartering decisions.**

---

## Rules for This Directory

| Rule | Detail |
|---|---|
| Every file here is synthetic | No real operational data may be placed here |
| Every file must declare synthetic status | Each file must contain a header stating it is synthetic |
| Files must not be moved to `data/raw/` | Synthetic data must not contaminate real data directories |
| Files must carry `SYNTHETIC` provenance | When loaded into TideForge, `is_synthetic=True` must be set |
| Files must not influence production decisions | Engines must gate on `provenance.is_decision_safe` |

---

## Current Contents

*(Empty — synthetic datasets will be added as needed in Phase C and beyond.)*

---

## What Belongs Here

- Synthetic freight rate time series for forecasting model development
- Synthetic procurement requirements for pipeline testing
- Monte Carlo simulation seeds and parameters for testing
- Test fixtures used in pytest

---

## What Does NOT Belong Here

- Real Baltic Exchange data (goes in `data/raw/` with appropriate provenance)
- Real port physical characteristics (goes in `data/reference/` with AUTHORITATIVE provenance)
- Real vessel specifications (goes in `data/reference/` with appropriate provenance)

---

*This file is the authoritative README for `data/synthetic/`.*
*Last updated: Recovery Phase A — 2026-09-04*
