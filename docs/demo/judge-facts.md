# TideForge judge facts — verified claims only

These statements are safe to use only with their stated evidence boundary.

| Verified fact | Evidence / boundary |
|---|---|
| TideForge is built for SIH2026 problem statement SIH26006 sponsored by the Ministry of Steel. | Repository `AGENTS.md`; project identity, not an operational data claim. |
| TF-RC01 evaluates a synthetic 75,000 MT coking-coal parcel from DBCT / Port of Hay Point to Paradip. | `data/reference/scenarios/tf-rc01-decision-v1-input.json`; scenario assumption, not a SAIL record. |
| The reference decision uses 5,000 scenarios and random seed 26006. | Decision input and `GET /v1/reference-cases/tf-rc01/decision`; reproducible scenario configuration. |
| The current governed reference result recommends FIX with 100% fixation. | Live reference-decision endpoint and checked result summary. Prototype decision support only. |
| The optimizer compares FIX, WAIT and PARTIAL FIX strategies using common random numbers and a bounded fixation grid. | Decision engine contract/tests and returned strategy set. No LLM generates or overrides the recommendation. |
| CVaR95 is reported as the mean total cost in the worst 5% of simulated outcomes. | Decision-engine definition/tests; scenario metric, not observed loss. |
| Paradip Berth 03 is FEASIBLE for the supplied synthetic reference-vessel particulars; DBCT Berth 1 remains UNKNOWN because admissible operating limits are unresolved. | `GET /v1/reference-cases/tf-rc01`; authoritative port/terminal source snapshots plus conservative feasibility logic. No operational clearance. |
| The route is a 4,916.595 NM open-source SCGraph/Marnet maritime-route approximation. | Versioned route artifact in the TF-RC01 response. Not AIS, berth-to-berth navigation, or a certified passage plan. |
| TF-RC01’s complete synthetic scenario cost is USD 952,659.52, or USD 12.7021 per delivered MT. | Deterministic voyage-economics artifact. Implied economic cost, not a quote or forecast market freight rate. |
| The historical Panamax PI artifact is research-only, CC BY 4.0, and linked to DOI 10.17632/t76ckh2ygg.1. | Dataset/model registry and forecast API. It is not a licensed Baltic production feed or SAIL evidence. |
| The freight model promotion result is BASELINE_WINNER. | Untouched chronological level holdout: persistence MAE 301.0 index points; ML MAE 357.9065 over 56 observations. This is not an “accuracy percentage.” |
| Panamax PI forecasts remain index points and are not converted into DBCT→Paradip USD/MT. | Forecast contract and API output: `route_rate_conversion_permitted=false`. |
| The shock library contains fuel surge, port congestion, freight surge/drop, supply tightness and cyclone disruption overlays. | `data/reference/decision/shock-presets-v1.json`; assumptions only, with no current-conditions claim. |
| Numerical India-impact values shown by the UI are scenario-estimated comparisons and `verified_realized_savings=false`. | Decision API `impact` object. They are not realized enterprise savings. |
| The platform separates probabilistic forecasting from quantitative optimization. | Domain/API boundary: forecast distribution → optimizer → recommendation. |

## Claims judges may ask about that remain unknown

- Any actual SAIL tender, voyage, fixture, charter rate, invoice or realized saving.
- Live freight, bunker, port congestion, cyclone or vessel-availability conditions.
- DBCT admissible LOA, beam and operating-draft acceptance limits.
- Exact current Paradip pilot-boarding coordinate.
- Licensed Baltic production evidence or a route-specific freight-rate model.

Unknowns must stay unknown; they are not zero and are never filled with demo values.
