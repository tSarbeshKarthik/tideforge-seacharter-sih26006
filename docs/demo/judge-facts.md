# TideForge judge facts — verified claims only

These statements are safe to use only with their stated evidence boundary.

## Freight forecasting first. Charter optimization second.

Freight-rate forecasting is the primary predictive problem. Our current open-data
prototype forecasts Panamax market movement because we do not have a licensed
route-specific fixture-rate target. In deployment, historical fixture rates become
the supervised USD/MT target, while Panamax index, bunker price, vessel availability,
distance, timing and port conditions become model features. The charter optimizer
is the downstream consumer of that forecast.

Forecasting creates value when it changes the chartering decision; the optimizer
is therefore downstream application, not a replacement for freight forecasting.
That is the value proposition, not a claim that a forecast has changed TF-RC01:
the base remains FIX 100%, and its market mapping sensitivity/cap remain zero.

## From repeated spot contracts to multi-voyage coverage

**How does TideForge help move from repeated spot contracts to short-/medium-term
multiple-voyage contracts?**

TideForge does not blindly replace spot contracts. It forecasts the freight
environment, evaluates repeated spot exposure against multi-voyage structures such
as Contract of Affreightment (COA), simulates their expected cost and tail-risk
behaviour, and recommends the contract structure and fixation level with the best
risk-adjusted outcome.

**SPOT:** Single-voyage exposure at prevailing market terms. Flexible, but exposed
to repeated short-term freight volatility.

**Contract of Affreightment (COA) / multi-voyage contract:** An agreed cargo quantity
carried across multiple voyages or over a defined period, improving capacity and
cost predictability when economically justified.

Freight forecast → market-entry timing / uncertainty → SPOT vs multi-voyage
contract comparison → fixation exposure → FIX / WAIT / PARTIAL FIX.

TideForge evaluates when repeated spot chartering should remain optimal and when
short- or medium-term multi-voyage coverage becomes preferable. In the prototype,
the comparison uses assumed SPOT and COA-style capacity, not a full multi-voyage
inventory schedule or actual commercial offers. Route-specific USD/MT forecasting
still requires historical fixture-rate targets; PI-to-USD/MT conversion remains
prohibited, and TF-RC01's market mapping sensitivity/cap remain zero.

For the TF-RC01 base reference case, the optimizer currently prefers **FIX / 100%
fixation / SPOT / TF-RC01-SPOT-FIX-100** under the modeled assumptions. TideForge
does not force multi-voyage contracting; it recommends it only when its
risk-adjusted economics outperform repeated spot exposure. This clarification
does not change candidate economics, objective weights or the optimizer.

## SIH26006 implementation mapping

| Problem-statement requirement | TideForge implementation |
| --- | --- |
| Freight forecasting | Panamax forecasting layer + proposed route-rate forecast architecture; USD/MT target history not supplied. |
| Vessel chartering | Downstream FIX / WAIT / PARTIAL FIX optimizer. |
| Repeated spot vs short-/medium-term multi-voyage coverage | Assumed SPOT vs COA-style capacity comparison by risk-adjusted economics; full multi-voyage inventory scheduling is not implemented. |
| Bulk cargo | TF-RC01 synthetic coking-coal case, 75,000 MT voyage basis. |
| Overseas sourcing | Queensland / Hay Point / DBCT reference context. |
| East Coast India | Paradip / Visakhapatnam prototype reference and feasibility coverage; TF-RC01 targets Paradip. |
| Optimization | Monte Carlo + CVaR95 + Cost of Waiting; assumptions remain explicit. |
| Explainability | Provenance + Decision Ledger + reproducibility fingerprints. |

Current model modes form the **freight-market forecasting layer**:

- `BASELINE_WINNER`: official governed H14 index-point research contract, unchanged.
- v6.4: frozen-before-evaluation Panamax H10 market model, internal-only; unchanged artifact and fallback role.
- v8: extended-history Panamax H10 point model, internal-only, rights unresolved;
  archived through March 2025, `RETROSPECTIVE_LOCKBOX_NOT_PRISTINE`. No v8 intervals
  or reproduced probabilistic calibration are served.

H10 is a log-return signal over published observations, not a calendar-day USD/MT
forecast. The new `/freight-forecast` surface displays the actual served mode;
missing signals stay unavailable. It never relabels H14 index quantiles as v8
uncertainty. Direct PI → USD/MT conversion: prohibited.

Production pathway (proposed, not live): historical SAIL / enterprise charter
fixtures + licensed market data + bunker data + port / vessel / AIS inputs →
point-in-time features → supervised route-specific USD/MT model with validated
uncertainty → scenario simulation → charter optimizer → procurement impact.
Require documented rights, comparable fixture terms and chronological validation;
do not imply enterprise fixtures, AIS or licensed feeds are currently installed.

## Verified facts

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
| The shock library contains fuel surge, port congestion, freight surge/drop, supply tightness and Severe weather disruption overlays. | `data/reference/decision/shock-presets-v1.json`; assumptions only, with no current-conditions claim. |
| Numerical India-impact values shown by the UI are scenario-estimated comparisons and `verified_realized_savings=false`. | Decision API `impact` object. They are not realized enterprise savings. |
| The platform separates probabilistic forecasting from quantitative optimization. | Domain/API boundary: forecast distribution → optimizer → recommendation. |

## Severe weather disruption — stress test, not prediction

**Hypothetical stress scenario — not a weather forecast.** TideForge does not
forecast weather or cyclones. Selecting this scenario manually applies a
hypothetical operational shock to stress-test the existing charter recommendation
under severe-weather-related delay, waiting and productivity assumptions.
A future production system could ingest an authoritative external weather forecast
as an input, but no such live feed exists in the current prototype. No IMD, AIS or
weather integration is implied. The existing shock values and 5,000-scenario
engine are unchanged.

## Claims judges may ask about that remain unknown

- Any actual SAIL tender, voyage, fixture, charter rate, invoice or realized saving.
- Live freight, bunker, port congestion, cyclone or vessel-availability conditions.
- DBCT admissible LOA, beam and operating-draft acceptance limits.
- Exact current Paradip pilot-boarding coordinate.
- Licensed Baltic production evidence or a route-specific freight-rate model.

Unknowns must stay unknown; they are not zero and are never filled with demo values.
