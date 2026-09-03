# TideForge Data Provenance Policy

> **Version:** 1.0 — Recovery Phase A
> **Status:** Authoritative
> **Applies to:** All data entering TideForge systems

---

## Purpose

TideForge makes freight chartering recommendations that affect real procurement decisions and foreign exchange expenditure. The integrity of every data point in the system must be traceable, verifiable, and honest.

This policy defines how data provenance is recorded, enforced, and audited.

---

## The Fundamental Rule

> **If you cannot prove where a number came from, it must remain `null`.**
>
> A fake zero is not a safe default. An unknown fact labelled as unknown is far more valuable than a fabricated fact that looks authoritative.

---

## Provenance Quality Classes

All data in TideForge carries a `ProvenanceQuality` classification:

| Class | Trust Level | Examples | Decision-Safe? |
|---|---|---|---|
| `AUTHORITATIVE` | Highest | Ministry of Steel publications, Paradip Port Authority tariffs, VCTPL operational data | ✅ Yes |
| `PUBLIC_THIRD_PARTY` | High | Baltic Exchange indices (public), UNCTAD maritime statistics, World Bank commodity data | ✅ Yes |
| `LICENSED` | Medium | Clarksons Research, Drewry Shipping, VesselsValue, S&P Global (licensed) | ✅ Yes |
| `ENTERPRISE` | Medium | Steel plant internal operational data from a partner enterprise | ✅ Yes |
| `SYNTHETIC` | Low / Dev only | Generated data, simulations, test fixtures | ❌ No |
| `UNKNOWN` | Lowest | Provenance not yet established | ❌ No |

**Decision-Safe** means the data may be used in a live chartering decision output.

Synthetic and Unknown provenance data must be clearly labelled and must not propagate to the FIX / WAIT / PARTIAL_FIX decision output.

---

## Synthetic Data Rules

1. **Explicit labelling:** Every synthetic dataset, model, or computation must carry `is_synthetic=True` and `quality_class=SYNTHETIC`.
2. **Validation enforcement:** The `Provenance` model rejects `is_synthetic=True` with any quality class other than `SYNTHETIC`.
3. **No production contamination:** Synthetic data must not appear in live decision outputs.
4. **Clear documentation:** All synthetic data files must include a header stating they are synthetic.
5. **Repository location:** Synthetic data lives in `data/synthetic/` only. It must not be placed in `data/raw/`, `data/processed/`, or `data/reference/`.

---

## Port and Vessel Data

Port physical characteristics (draft limits, LOA limits, throughput rates) and vessel specifications must come from:
- **Port authority publications** (primary source)
- **IMO ship registration** (for vessel identifiers and dimensions)
- **Commercially licensed ship databases** (Clarksons, VesselsValue)

**Never:**
- Estimate or round port dimensions to "reasonable" values
- Use secondary sources for safety-critical physical limits
- Record a port dimension as 0.0 when the actual value is unknown

---

## Freight Rate Data

Freight rates are commercially sensitive market data. TideForge must:
- Only use rates from Baltic Exchange (licensed or public), broker reports with clear attribution, or enterprise operational data
- Record the exact source, date, route code, and vessel class for every rate observation
- Never estimate or interpolate a rate and present it as an observed rate
- Store observed rates in `MarketObservation` with full provenance

---

## Government and Regulatory Data

Data from Indian government sources (Ministry of Steel, port authorities, customs) is `AUTHORITATIVE` when:
- Retrieved directly from the publishing authority's official website or publication
- The URL, effective date, and retrieval date are recorded
- The data has not been materially transformed from the source

---

## Data Provenance Record

Every `Provenance` record should capture:

Until a source has actually been verified, represent it without invented metadata:

```python
Provenance(
    source_name=None,
    source_url=None,
    publisher=None,
    retrieved_at=None,
    effective_date=None,
    license_class=None,
    quality_class=ProvenanceQuality.UNKNOWN,
    is_synthetic=False,
)
```

Phase B will add real records only after source URLs, publishers, retrieval timestamps,
effective dates, and licence terms have been verified.

---

## Source Registry

A machine-readable source registry will be maintained at:

`data/reference/source_registry.json`

(To be created in Phase B)

---

## Violations and Remediation

| Violation | Required Action |
|---|---|
| Synthetic data in `data/raw/` or `data/processed/` | Move to `data/synthetic/` immediately |
| Fabricated port dimension | Replace with `null` and file a data gap issue |
| Rate with no provenance | Remove from production; keep in `data/synthetic/` if synthetic |
| `is_synthetic=True` with non-SYNTHETIC quality class | Blocked by model validation |
| Undocumented source | Mark as `UNKNOWN` until provenance is established |

---

## Responsibilities

| Role | Responsibility |
|---|---|
| All contributors | Assign provenance to every data point you introduce |
| AI agents | Follow these rules strictly; flag gaps rather than fabricating |
| Team lead | Review provenance of all data entering the decision pipeline |

---

*This policy is authoritative. Violations must be remediated before data enters the decision pipeline.*
*TideForge Data Provenance Policy v1.0 — 2026-09-04*
