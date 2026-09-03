# TF-RC01 — Prototype Reference Case

> **Reference Case Identifier:** TF-RC01
> **Type:** Synthetic Procurement Requirement
> **Status:** Development and testing reference only
> **Created:** Recovery Phase A — 2026-09-04

---

## ⚠️ Synthetic Data Warning

**This entire reference case is synthetic.**

- The procurement requirement is synthetic (generated for development).
- No actual freight rate exists for this requirement.
- No optimization result exists for this requirement.
- Real port physical facts will be provenance-backed when ingested in Phase B.
- Vessel characteristics are illustrative only.
- Modelled maritime routes are for voyage economics modelling, **not for navigation**.

---

## Reference Case Summary

| Field | Value |
|---|---|
| **Reference** | TF-RC01 |
| **Commodity** | Coking Coal (metallurgical grade) |
| **Commodity type** | `COKING_COAL` |
| **Volume** | ~450,000 MT (synthetic) |
| **Tolerance** | ±5% |
| **Planning horizon** | 90 days |
| **Risk profile** | `BALANCED` |
| **Data quality** | `SYNTHETIC` throughout |

---

## Origin Terminal

**Dalrymple Bay Coal Terminal (DBCT) / Port of Hay Point, Queensland, Australia**

This is the synthetic case's origin label. Its identifiers and operational facts remain
unknown until they are verified and recorded with provenance in Phase B.

| Field | Value | Provenance |
|---|---|---|
| UN/LOCODE | **Unknown — Phase B** | Not yet verified |
| Operator | **Unknown — Phase B** | Not yet ingested |
| Coordinates | **Unknown — Phase B** | Not yet ingested |
| Max vessel DWT | **Unknown — Phase B** | Not yet ingested |
| Max draft | **Unknown — Phase B** | Not yet ingested |
| Annual throughput | **Unknown — Phase B** | Not yet ingested |

> **Note:** Physical port characteristics (draft limits, vessel size limits, throughput rates) will be populated in Phase B from authoritative sources (DBCT operator publications, port authority data). They are not estimated here.

---

## Destination Alternatives

The following East Coast Indian ports are candidate discharge ports for this reference case. Physical characteristics will be populated in Phase B from authoritative sources.

### Paradip Port (Odisha)

| Field | Value | Provenance |
|---|---|---|
| UN/LOCODE | **Unknown — Phase B** | Not yet verified |
| Operator | **Unknown — Phase B** | Not yet ingested |
| Max vessel DWT | **Unknown — Phase B** | Not yet ingested |
| Bulk coal berths | **Unknown — Phase B** | Not yet ingested |

### Visakhapatnam Port (Andhra Pradesh)

| Field | Value | Provenance |
|---|---|---|
| UN/LOCODE | **Unknown — Phase B** | Not yet verified |
| Operator | **Unknown — Phase B** | Not yet ingested |
| Max vessel DWT | **Unknown — Phase B** | Not yet ingested |
| Bulk coal berths | **Unknown — Phase B** | Not yet ingested |

> **Phase B requirement:** Terminal roles and cargo-handling capabilities must be verified
> from authoritative port or terminal sources before use.

---

## Synthetic Procurement Requirement

```python
# ⚠️ SYNTHETIC — for development and testing only

ProcurementRequirement(
    reference="TF-RC01",
    commodity=CommodityType.COKING_COAL,
    required_volume_mt=450_000.0,       # SYNTHETIC
    tolerance_pct=0.05,
    requirement_date=date(2026, 9, 4),  # SYNTHETIC
    laycan_start=date(2026, 10, 15),    # SYNTHETIC
    laycan_end=date(2026, 10, 25),      # SYNTHETIC
    required_delivery_by=date(2026, 12, 4),  # SYNTHETIC
    risk_profile=RiskProfile.BALANCED,
    budget_ceiling_usd_per_mt=None,     # Not yet known
    provenance=SYNTHETIC_PROVENANCE,
)
```

---

## Freight Rate

**No freight rate exists for this reference case.**

A freight rate will be produced by the freight forecasting engine in Phase C, as a probabilistic distribution (p10, p25, p50, p75, p90 in USD/MT). It will not be manually entered.

---

## Optimization Result

**No optimization result exists for this reference case.**

The FIX / WAIT / PARTIAL_FIX recommendation will be produced by the portfolio optimization engine in Phase E. It will not be manually determined.

---

## Modelled Route Note

The maritime route Dalrymple Bay → Paradip / Visakhapatnam will be **modelled** for voyage economics purposes in Phase D. This modelled route is:
- An approximation for economic computation (distance, transit time, fuel consumption)
- Not a navigational route
- Not suitable for actual vessel routing or navigation
- Subject to revision when authoritative route data is available

---

## Phase B Data Gaps

The following facts are required for full TF-RC01 operationalization but are not yet available:

| Gap | Required For | Phase |
|---|---|---|
| DBCT max vessel DWT and draft | Feasibility | B |
| Paradip bulk coal berth specs | Feasibility | B |
| Visakhapatnam bulk coal berth specs | Feasibility | B |
| C5 route Baltic Exchange historical data | Forecasting | C |
| Dalrymple Bay → Paradip modelled distance | Voyage Economics | D |
| Dalrymple Bay → Visakhapatnam modelled distance | Voyage Economics | D |

---

*TF-RC01 is the canonical reference case for TideForge development and testing.*
*All computations using this case must carry SYNTHETIC provenance.*
