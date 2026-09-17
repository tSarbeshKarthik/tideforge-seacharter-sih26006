# TideForge external readiness certification

Validated **2026-09-17**, starting from clean, synchronized `main` at
`a45d66f71290c686a178391b584566d16585fad6` (889 Python / 72 frontend tests).

**Verdict: TIDEFORGE EXTERNAL SYSTEM COMPLETE.** This certifies the implemented,
governed competition system and its public-repository demonstration. It does not
certify a live commercial model, operational charter clearance or realized savings.

Release commit: the commit introducing this report and the final product changes,
with message `feat: complete TideForge external competition system`. Resolve its
exact immutable ID with:

```sh
git log -1 --format=%H -- docs/validation/external-readiness-final.md
```

This avoids a self-referential hash inside its own commit. The final delivery
message records that commit and remote synchronization.

Machine-readable evidence: [external-readiness-final.json](external-readiness-final.json).
Setup: [SIH deployment and demonstration](../deployment/sih-demo.md).

## Architecture and product journey

The existing native Next.js shell retains its light direction, typography,
landing, six navigation destinations and frozen reference views. New operator
components consume the generated v2 domain contracts through an allowlisted
server proxy. Python remains responsible for forecasting, feasibility, economics,
scenario generation, optimization and deterministic explanations. No LLM produces
a recommendation or numerical justification.

**Operator planning** is the default. Enter cargo, five-country origin scope,
East-Coast destination, dates, four vessel classes and explicit risk/grid inputs.
Commercial scope, parcels, loading/review dates and optional JSON-backed evidence,
vessels, positions, inventory and offers use progressive disclosure. The linked
schema supplies typed field constraints. Advanced evidence integration currently
uses typed JSON, rather than bespoke editing screens for every nested domain field.

Readiness separates request, freight data/model, origin, destination, vessel,
route, economics, contract, optimization and execution. Evaluate or evaluate-and-save;
read the blocked reasons if no recommendation exists. Rate forecasts retain fixing
window, laycan, class, model/cutoff, calibration and provenance. No approved model
is installed by default; MODEL REQUIRED is correct. Index research is visually
separate and never converted to USD/MT.

Mission Control presents the custom result and candidate constraints. Charter
Decision shows repeated SPOT, short/medium COA and partial coverage only when
evaluated, independent price fixation/capacity coverage, risk and voyage schedules.
WAIT includes committed review dates. Inventory is shown only when supplied;
backend shortage/storage aggregates are displayed, with no invented daily stock
series. Positioning includes observed timestamp and commercial availability
boundaries. War Room V2 keeps seed/count from the declared base scenarios, labels
manual changes STRESS and displays backend outcome comparisons and convergence.

Intelligence contains sources, missing evidence, rejected alternatives,
deterministic explanations, computed additive break-even values and decision
receipts. No unsupported freight/congestion/parcel thresholds are invented. India
Impact uses only backend modeled custom-plan metrics. Source status is not a live
feed heartbeat; installed catalogs still require per-request rights/readiness checks.

**TF-RC01 Reference Demo** loads only through its explicit action. Backend failure
can use the tracked reference artifacts in that mode alone. Failed custom requests
cannot substitute reference outputs. **Research / evidence** independently exposes
archived H14 evaluation and governance. Optional v6.4 and v8 selection rules remain
unchanged; the default launcher disables internal model overrides.

Input or mode edits invalidate all dependent outputs, including the evidence-count badge. Abort controllers, generation
IDs and response request-ID/mode checks reject stale or mismatched responses.
Scenario edits clear old stress output while preserving its explicitly separate
base plan. Errors include safe field locations and retry guidance.

## SIH26006 coverage matrix

“IMPLEMENTED — DATA DEPENDENT” means complete governed functionality exists but
requires scope-appropriate authentic data. Missing facts remain unknown or blocked;
this classification is not a claim that every port/model is operationally ready.

| ID | Requirement | Classification | Code-backed implementation / boundary |
|---|---|---|---|
| A | Historical freight-market data | IMPLEMENTED — DATA DEPENDENT | `forecasting/fixture_ingestion.py`, fixture contracts, archived H14 research; commercial history requires rights. |
| B | Future freight outlook | IMPLEMENTED — DATA DEPENDENT | `forecasting/route_rate/runtime.py`, rolling-origin evaluation and approved registry; UI MODEL REQUIRED gate. |
| C | Handysize | IMPLEMENTED — DATA DEPENDENT | `optimization/candidate_builder.py`, four-class operator selector; particulars required. |
| D | Supramax | IMPLEMENTED — DATA DEPENDENT | Same candidate pipeline; synthetic tests allow Supramax to win. |
| E | Panamax | IMPLEMENTED — DATA DEPENDENT | Same pipeline; TF-RC01 remains explicitly synthetic. |
| F | Capesize | IMPLEMENTED — DATA DEPENDENT | Same pipeline; class never supplies invented physical particulars. |
| G | Australia | IMPLEMENTED — DATA DEPENDENT | `location-scope-v1.json`, country scope and separate DBCT/Hay Point identities. |
| H | United States | IMPLEMENTED — DATA DEPENDENT | Country scope selectable; resolved origin evidence required. |
| I | Mozambique | IMPLEMENTED — DATA DEPENDENT | Country scope selectable; resolved origin evidence required. |
| J | Russia | IMPLEMENTED — DATA DEPENDENT | Country scope selectable; resolved origin evidence required. |
| K | Indonesia | IMPLEMENTED — DATA DEPENDENT | Country scope selectable; resolved origin evidence required. |
| L | Paradip | IMPLEMENTED — DATA DEPENDENT | Installed authoritative reference; custom-vessel constraints still apply. |
| M | Visakhapatnam / Vizag | IMPLEMENTED — DATA DEPENDENT | Installed layered port reference; no booking clearance inferred. |
| N | Gangavaram | IMPLEMENTED — DATA DEPENDENT | Selectable planning identity, operational evidence required. |
| O | Gopalpur | IMPLEMENTED — DATA DEPENDENT | Selectable planning identity, operational evidence required. |
| P | Dhamra | IMPLEMENTED — DATA DEPENDENT | Selectable planning identity, operational evidence required. |
| Q | Sagar / Sandheads | IMPLEMENTED — DATA DEPENDENT | Two separate unresolved maritime-area identities, never verified berths. |
| R | Haldia | IMPLEMENTED — DATA DEPENDENT | Selectable planning identity, operational evidence required. |
| S | LOA | IMPLEMENTED — DATA DEPENDENT | Candidate constraint engine / existing authoritative feasibility, displayed evidence. |
| T | Beam | IMPLEMENTED — DATA DEPENDENT | Same constraint-level assessment; UNKNOWN and REJECTED distinct. |
| U | Draft | IMPLEMENTED — DATA DEPENDENT | Laden-draft and governed port/parcel constraints; no inferred clearance. |
| V | Handling constraints | IMPLEMENTED — DATA DEPENDENT | Commodity, equipment/productivity and restrictions remain source dependent. |
| W | Market-entry timing | IMPLEMENTED — DATA DEPENDENT | Bounded review dates, FIX/WAIT/PARTIAL strategies, no future oracle. |
| X | Vessel selection | IMPLEMENTED — DATA DEPENDENT | Mixed-vessel schedule enumeration and deterministic ranking. |
| Y | SPOT | IMPLEMENTED — DATA DEPENDENT | Explicit repeated SPOT comparison and residual exposure. |
| Z | Short/medium multi-voyage | IMPLEMENTED — DATA DEPENDENT | Complete supplied COA terms, partial coverage, floating/fixed prices; no forced COA winner. |
| AA | Idle/waiting | IMPLEMENTED — DATA DEPENDENT | Supplied costs and joint scenarios, distinct risk metrics. |
| AB | Repositioning | IMPLEMENTED — DATA DEPENDENT | `voyage/positioning.py`, known/unknown position, timestamps, ballast and availability. |
| AC | Risk warnings | IMPLEMENTED | Expected cost, economic CVaR95, nullable monetized CVaR, shortfall/late frequencies and assumption labels. |
| AD | Bulk procurement planning | IMPLEMENTED — DATA DEPENDENT | Cargo-conserving multi-voyage search, demand and optional inventory constraints. |
| AE | Explainability | IMPLEMENTED | `decision/planning_explanations.py`, backend reasons, rejection and computed break-even outputs. |
| AF | Operator dashboard | IMPLEMENTED | `operator-provider.tsx`, `operator-views.tsx`, six existing routes, explicit modes. |
| AG | Scenario testing | IMPLEMENTED | `simulation/joint_scenarios.py`, eight dimensions, common draws, seed/count and convergence diagnostics. |
| AH | Provenance/governance | IMPLEMENTED | Rights/availability gates, fingerprints, isolated sources, durable append-only ledger and bounded APIs. |

Source paths in this matrix are relative to `services/intelligence`, except the
location registry (`data/reference/planning`) and UI (`apps/web/src/components`).
The matrix found and resolved code gaps in UI integration, request state safety,
position timestamp display, mobile navigation, durable receipts and deployment.
Remaining unavailable capabilities require external evidence, not fabricated defaults.

## Validation evidence and claims boundary

### Actual source evidence

Existing archived authoritative port references retain their provenance and
limitations. H14 historical index evaluation remains research-only and
BASELINE_WINNER. This release does not run or claim a new commercial backtest.

### Synthetic/reference validation

`test_route_rate_forecasting.py` verifies ingestion, rights, point-in-time features,
chronological/rolling-origin splits, strong baselines, frozen model selection,
calibration availability, OOD, numeric serialization and fail-closed promotion.
Synthetic pipeline success is not commercial model accuracy.

`test_external_planner.py` verifies all vessel classes, UNKNOWN/CONDITIONAL/REJECTED,
SPOT/short COA/medium COA/partial coverage, independent price/capacity, inventory and
cargo conservation, non-anticipative FIX/WAIT/PARTIAL behavior, unsupported review
horizons, known/unknown positioning, expected cost and both CVaR definitions,
convergence, timeouts, bounded grids, source failures and deterministic break-even.
Existing cross-platform v8 forensic governance tests remain intact. No private v8
artifact was recovered, changed, committed or promoted in this pass.

New tests cover atomic concurrent ledger writes, append-only enforcement, integrity,
lookup, safe persistence failure, authentication, payload/collection/scenario limits,
source failure isolation and field-safe validation. Browser tests cover real-backend
blocked readiness/commit, all geography/classes, approved-model absence, request races,
explicit reference loading, synthetic populated schedules/risk/positioning/stress,
foreign origins, payload bounds, keyboard/dialog behavior and mobile navigation.

Allowed claims: governed route-rate architecture, data-dependent multi-vessel and
multi-voyage optimization, deterministic reference simulations, transparent evidence
and persistent decision receipts. Prohibited: invented live rates, synthetic-derived
commercial accuracy, port clearance, live AIS/weather availability, realized savings,
actual SAIL orders or recovered canonical v8.

## TF-RC01 invariance

| Field | Exact repository value |
|---|---|
| Recommendation | FIX / 100% / SPOT |
| Strategy | `TF-RC01-SPOT-FIX-100` |
| Expected scenario cost USD | `2116732.1627660645` |
| Economic CVaR95 USD | `3455321.747863965` |
| Objective USD | `2776968.5175503297` |
| Voyage cost USD | `952659.5238357527546796256299` |
| Voyage cost USD/MT | `12.70212698447670339572834173` |
| Scenarios / seed | `5000` / `26006` |
| Scenario fingerprint | `23652f9e5123e2e03a5f9d03e292ef55be2f62b0407db5628ea7284e4c88821e` |
| Decision output SHA-256 | `a6953df963993d65ba54c20d2040587a30eeb075095a1382fdce8b90f6f9a0ee` |
| Voyage output SHA-256 | `aba70c075345885a23541580b9f9ad9368ff05d6bdc16684076b3ed7415761e8` |

The frozen engines, reference files, forecast models, v8 governance, H14, v6.4,
Cost of Waiting, India Impact values, severe-weather stress logic, reference views,
landing and existing visual CSS have not changed. Additions to v2 only bound fixation
array length and expose the supplied position timestamp. No quantitative optimizer
objective or candidate economics changed.

## Verification and deployment

| Gate | Result |
|---|---|
| Full Python tests | **906 passed** (889 baseline + 17 new) |
| Frontend unit/contract tests | **76 passed** (72 baseline + 4 new) |
| Browser tests | **9 passed** |
| Ruff | Passed |
| Strict mypy | Passed, 115 source files |
| Generated domain contracts / domain build | Passed |
| ESLint / TypeScript / production build | Passed |
| `npm run verify` | Passed locally, in the clean clone, and on Ubuntu CI |
| `npm audit` | 0 vulnerabilities |
| `pip check` | No broken requirements |
| Accessibility | No axe A/AA/2.1-AA violations in tested desktop/mobile form and dialog or populated synthetic result; focus return / Escape verified |
| Demo launcher | Both services returned HTTP 200; Ctrl+C stopped both |
| Clean environment | Fresh public Git clone, independent Python venv, pinned install and `npm ci`; full verification and 9 browser tests passed without private assets |

The final clean environment used a separate local Git clone of the feature branch,
so Git-based integrity tests exercised the committed public files. No private incoming artifacts,
venv, node_modules or caches were copied. Fresh dependencies came from package
installation (ordinary download caches may be reused). The current checkout and
clean clone were verified separately. macOS arm64 passed locally; Ubuntu x86_64
passed the complete public CI workflow, including all 906 Python / 76 frontend /
9 browser tests and both original output hashes. See the [observed successful CI run](https://github.com/PSR2008/TideForge/actions/runs/35230309462).

Linux CI reproduced both original reference hashes after selecting NumPy 2.5.2’s
portable partition path (`NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4` on x86 only).
The default x86 SIMD partition changed three unselected-alternative fields by
less than 1e-9 USD through tail-reduction order; the selected result, scenario
fingerprint and voyage hash already matched. No formula or expected hash was
changed. The demo launcher applies this environment setting on x86; deployment
instructions require it for separate x86 processes. ARM leaves it unset.
This follows NumPy 2.5.2’s [partition dispatch](https://github.com/numpy/numpy/blob/v2.5.2/numpy/_core/src/npysort/selection.cpp)
and [X86_V3/X86_V4 build targets](https://github.com/numpy/numpy/blob/v2.5.2/numpy/_core/meson.build).

CI pins Python 3.12.10, matching the frozen research manifests, and leaves test-mode
selection to each test fixture. The launcher and browser-service configuration
still explicitly select governed mode. CI runs the pinned Python and JS installs, full verify, audit, pip check and Chromium
browser suite. Deployment uses loopback services behind an authenticated gateway;
there is no invented enterprise IAM or tenant isolation. Persistent storage and
private evidence configuration are described in the deployment guide. Read receipts
verify their fingerprints; full recomputation requires original authorized inputs.
The ledger is append-oriented SQLite, not a signed tamper-proof external authority.

## External-data-only dependencies

- Authorized historical fixture targets, comparable commercial scope, sufficient
  temporal/segment support and an approved out-of-sample route-rate model.
- Current authoritative port/berth/handling details for unpopulated destinations,
  and resolution of country-level origin and Sagar/Sandheads location semantics.
- Source-backed nominated vessels, positions, commercial availability, route and
  cost evidence, and actual complete COA/spot offers.
- Inventory/consumption and delivery obligations if inventory analysis is wanted.
- Licensed/authorized live AIS, congestion and weather feeds if live claims are
  wanted, plus calibrated joint evidence if calibrated risk claims are wanted.

The application remains useful with these absent: it shows readiness, constraints,
missing evidence, honest blocked results and durable assessment records, plus the
explicit offline-capable TF-RC01 demonstration.

## Exact changed-file manifest

- `.env.example`
- `.github/workflows/verify.yml`
- `.gitignore`
- `README.md`
- `apps/web/src/app/(operations)/layout.tsx`
- `apps/web/src/app/api/tideforge/planning-schema/route.ts`
- `apps/web/src/app/api/tideforge/planning/[...path]/route.ts`
- `apps/web/src/app/api/tideforge/research/route.ts`
- `apps/web/src/components/app-shell.tsx`
- `apps/web/src/components/demo-provider.tsx`
- `apps/web/src/components/operator-provider.tsx`
- `apps/web/src/components/operator-views.tsx`
- `apps/web/src/components/operator.module.css`
- `apps/web/src/lib/operator-types.ts`
- `apps/web/src/lib/planning-state.d.mts`
- `apps/web/src/lib/planning-state.mjs`
- `apps/web/src/lib/server-data.ts`
- `apps/web/tests/landing.test.mjs`
- `apps/web/tests/planning-state.test.mjs`
- `docs/deployment/sih-demo.md`
- `docs/validation/external-readiness-final.json`
- `docs/validation/external-readiness-final.md`
- `package-lock.json`
- `package.json`
- `packages/domain/src/external-planning-v2.ts`
- `playwright.config.ts`
- `scripts/demo.py`
- `services/intelligence/decision/api_boundary.py`
- `services/intelligence/decision/ledger.py`
- `services/intelligence/decision/planning_api.py`
- `services/intelligence/decision/product_api.py`
- `services/intelligence/domain/planning_inputs.py`
- `services/intelligence/domain/planning_results.py`
- `services/intelligence/main.py`
- `services/intelligence/requirements-demo.lock`
- `services/intelligence/tests/test_internal_v8.py`
- `services/intelligence/tests/test_product_completion.py`
- `services/intelligence/voyage/positioning.py`
- `tests/e2e/fixtures/synthetic-plan.json`
- `tests/e2e/operator.spec.ts`
