# SeaCharter AI Phase 2/3 — Freeze Status

## Scope
This freeze covers the downstream decision-engine and integration layers, plus the
ML forecasting layer. **v8 (`seacharter_v8_extended.py`, artifact schema
`v8-extended-2012-2025`) is now the production default forecasting model**,
superseding v7 (`seacharter_v7_final.py`, schema `v7-final-corrected`) by using the
longer 2012-2025 BDI history instead of v7's 2012-2019 history. v7's own file,
artifact, and test coverage are untouched and remain usable — `sea_charter_integration.py`
dispatches between the two automatically based on the `schema_version` recorded
inside whichever `.joblib` artifact is passed in, so callers who explicitly pass a
v7 artifact path still get correct, fully-supported v7 behavior. New callers should
use `sea_charter_integration.DEFAULT_ARTIFACT_PATH`, which points at v8.

## Frozen guarantees
- `config/ports.json` is the single source of truth for port/berth records.
- `config/route_distances.json` is the single source of truth for configured planning distances. Current entries are planning-geodesic estimates and are never represented as navigational routes.
- Port `status` is strict: `FEASIBLE` only when required known constraints pass; `CONDITIONAL` when required information/approval remains unresolved; `INFEASIBLE` only for verified hard failures.
- Indicative/secondary geometry limits cannot create a hard infeasibility result.
- Specialized berth commodity mismatches are hard failures only when the commodity restriction is strongly evidenced; otherwise they are conditional.
- Booking readiness is separate from geometric feasibility and requires an explicit `booking_ready=true` profile flag.
- Voyage economics validates finite, bounded inputs and charges repositioning/waiting OPEX exactly once.
- Idle-vessel and cargo tables are validated for schema, IDs, dates, ports, ranges and duplicates; malformed records are not silently dropped.
- Risk scenarios are deterministic stress cases. Their BDI-to-freight mapping is explicitly a configurable proxy, not a route-freight forecast and not a probability model.
- Forecast outputs are validated before downstream use for finite positive levels, monotone P10/P50/P90 bands and return consistency; downstream conversion of log returns to levels is explicit (`current_index * exp(log_return)`) and never treated as a dollar freight rate.
- CMO ingestion locates Brent and Australian coal by column names rather than fixed offsets; WTI holiday markers are sanitized, and optional macro context is never inner-joined to the historical BDI training table.
- Economic assumptions reject numeric-looking strings and booleans where real numeric scalars are required; port boolean flags and constraint scopes are schema-validated.
- Rolling historical features are causal: rolling statistics at time t use only observations at or before t, and model scalers are contained inside fold-fitted sklearn pipelines.
- **v8-specific:** CI's genuine, documented negative-index period (Feb-Mar 2020) is disclosed via `load_raw()` metadata rather than crashing or being silently dropped; CI-derived features/targets whose log-return magnitude exceeds a threshold set well above every genuine historical move (`EXTREME_LOG_RETURN = 2.0`) are quarantined to NaN and excluded, rather than corrupting training with a near-zero-crossing artifact. `forecast_latest()` clips any raw prediction exceeding the largest real move ever seen for that vessel in training, reporting both the clipped and raw values plus an explicit warning. A 14-day anomalous data gap immediately preceding the most recent row is disclosed via a warning whenever the forecast origin falls within 60 days of it.
- v8's BDI history runs through 2025-03-20; more current BDI data (e.g. the small `Baltic Dry Index Historical Data.csv` snapshot) is still not injected into either frozen model in this release.

## Adversarial validation performed
- Numeric/string/bool type attacks, NaN/inf inputs, malformed optional context data, route reversal, forecast unit conversion, feature-causality checks, and fresh-package execution are covered by the release test suite.
- v8's disclosed metadata (CI negative-value count/date/range, anomalous gap, quarantined-cell count, feature schema) was independently re-derived from the raw source file and cross-checked against the shipped artifact's own recorded metrics before promotion to production default.

## Remaining planned upgrade
A longer BDI history has now been incorporated via v8 (2012-2025, previously 2012-2019).
What remains open: BDI data more current than 2025-03-20 is not yet injected into
either model, and a genuinely backtested multi-horizon market-entry optimizer is
still not part of this freeze.


- Route resolution checks explicit operator distance, configured directional lanes, symmetric lanes only when marked symmetric, same-port identity, then a clearly labelled planning-only great-circle fallback.
- Non-verified port reference geometry is never a hard feasibility decision; such candidates remain CONDITIONAL. Conditional candidates remain visible to optimization unless strict booking-ready mode is requested.
- CMO macro features use a fold-fitted P1/P99 clipper when CMO is enabled. The clipper is inside the estimator pipeline, so live OOD protection does not leak validation/test distributions into training folds.
- FRED WTI parsing treats `.` holiday markers as missing and does not silently forward-fill the external source.
