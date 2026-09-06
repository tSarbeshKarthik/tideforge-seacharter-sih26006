# Internal Panamax v6.4 serving mode

## Purpose and governance

TideForge has two deliberately separate serving selections:

| Selection | Activation | Official promotion |
| --- | --- | --- |
| `BASELINE_WINNER` | Default; flag absent or false | Existing registry unchanged |
| `INTERNAL_ML_WINNER` | Explicit backend flag true | None; internal-only eligibility |

The previously frozen `PANAMAX_PI_H10_V6_4_FROZEN` is eligible for internal
decision-signal experiments. The user-authorized private run reported
`INTERNAL_ML_BEATS_BASELINE`, labelled `INTERNAL_EXPLORATORY_VALIDATION` and
`USAGE_RIGHTS_UNRESOLVED`. That result is not approved external validation,
production evidence, official SIH evidence or a licensed market feed.

Private numerical results, predictions and receipts are deliberately not
copied into this document, registry or UI. They remain ignored locally and are
not runtime dependencies. The consumed period remains consumed; this change
does not rerun fresh evaluation or restore methodological freshness. The
private study's source-calendar gaps, excluded CI windows and structural-break
limitations remain relevant. Internal eligibility is not a claim of stable
cross-regime superiority or source endorsement.

The original `model_registry.json`, official H14 `/v1/freight/forecast` contract
and historical-replay behavior are unchanged. The separate
`data/reference/freight/internal_model_registry.json` records:

```text
official_serving = false
internal_serving = true
internal_status = INTERNAL_ML_WINNER
external_validation_status = USAGE_RIGHTS_UNRESOLVED
```

The frozen manifest remains an immutable freeze-time snapshot. Its original
non-serving flags describe that checkpoint; the new, separate eligibility
record governs this explicit opt-in mode without rewriting model history.

## Environment flag and reversal

Only the backend process reads `TIDEFORGE_INTERNAL_ML_V64`. Default: `false`.
Only an explicit case-insensitive `true` enables inference; missing or
unrecognized values stay off. No `NEXT_PUBLIC_` variable or browser toggle is
introduced. The frontend displays sanitized server-selected provenance only.

For a local internal backend session, from `services/intelligence`:

```powershell
$env:TIDEFORGE_INTERNAL_ML_V64 = "true"
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

To revert, restart the backend with the flag unset or `false`. No registry,
model, scenario or frontend rebuild is needed to return to the official path.
Environment configuration is not authentication: keep enabled deployments
restricted to the internal environment. Do not expose this mode as a public
production service or imply that its indicator grants data rights.

With the flag off, no internal artifact is read. Default decisions serialize
identically to the core engine: the optional metadata field is omitted, not
emitted as a new null field. Default Intelligence-page markup is unchanged.

## Frozen model and input integrity

No fitting, reweighting or tuning is performed. Models remain:

- StandardScaler + Ridge, alpha 10.
- Random Forest: 300 estimators, minimum leaf 5, max features 0.8, seed 42.
- Extra Trees: 300 estimators, minimum leaf 4, max features 0.8, seed 42.
- HistGradientBoosting: learning rate 0.04, max leaf nodes 12, L2 2, seed 42.
- Original validation-weighted ensemble and all other effective parameters.

Only the TideForge-generated pickle is loaded. Hardcoded identity pins and
registry entries must agree, and bytes are checked **before deserialization**:

| Object | SHA-256 |
| --- | --- |
| Frozen model | `de6d7bd84af8107c57c8c878e63509cc916f810edf715c5a7bc7fdfc6e48430a` |
| Frozen manifest | `2f49a3b2bdc44de1f429aec1a89bfa52c91a1d7584d19be64bee2c74cd2d25be` |
| Ordered feature schema | `31bba38543c3e8080d7dbba5ca2d2de31604a37aed81a26720aefac3fba2e0b5` |
| Archived input window | `927175a692c4dc5fed2716ee65dc05b5be156207bd3021b582fe873cf928a06c` |

The loader verifies candidate ID, cutoff 2019-07-31, seed, H10, ten-session
embargo, training-source hash, ordered features, estimator input widths,
effective estimator parameters and ensemble weights. Frozen source hashes
and dependency versions are also checked. No externally supplied pickle or
joblib and no caller-controlled path is accepted.

The installed serving window is **61 approved old Mendeley sessions ending
2019-07-31**. It is not a live input feed. It is CC BY 4.0 research material,
attributed to Totakura, Bangar Raju (2020), *baltic dry index freight rates47*,
Mendeley Data V1, DOI `10.17632/t76ckh2ygg.1`. Its source checksum is
`38f43ae99bbf7e3b65af7ee5470905a5868ddd3752c143fc97087bf82a6d55f9`.

`scripts/provision_internal_v64_window.py` reproducibly extracts this window
from those exact old approved bytes without fitting or reading fresh files.
Runtime needs only the committed window, metadata and locally trained model;
it never opens `data/incoming` or private receipts. Nothing from the quarantined
Investing-derived files is installed for serving.

## Features and forecast semantics

The existing frozen function generates all 28 ordered features:
HSI/SI/PI/CI log-return lags 1/5/10/20/60, PI sample volatility 10/20/60,
three log cross-index spreads and two calendar cyclic features. DTI, CTI,
CMO and WTI are excluded. Non-positive/non-finite values, missing fields,
insufficient history or unordered/duplicate dates fail closed. No imputation
or reordering of the feature schema is permitted.

Forecast origin is the end of the final archived session (UTC representation).
Inputs newer than the requested decision as-of are rejected. Release-time and
revision-vintage availability remain explicit research assumptions, not
certified intraday knowledge. The archived origin is retained even for the
2026 synthetic reference scenario; it is never re-dated as current evidence.

Target: dimensionless **ten-published-session PI log return**. No calendar-day
rescaling, deterministic future index level, route freight price or market
quote is produced. Because no certified future publication calendar or
calibrated predictive distribution is installed, no future target date or
p10/p25/p50/p75/p90 values are invented.

## Narrow H10 regime adapter

```text
Archived HSI/SI/PI/CI
  -> existing 28 features
  -> frozen four-model ensemble
  -> H10 PI log-return point signal r
  -> FREIGHT_MARKET_REGIME_SIGNAL
  -> existing Monte Carlo / Cost of Waiting / portfolio optimization
```

Adapter version: `H10_EXPM1_CLAMP_V1`.

```text
dimensionless_change = clamp(expm1(r), -1, +1)
adjustment = clamp(dimensionless_change * existing_sensitivity,
                   -existing_cap, +existing_cap)
```

The first bound prevents unbounded numerical influence; positive values at
or above log(2) saturate without overflowing exp. It is a declared safety
bound, not a fresh-result-tuned threshold. Zero adjustment is canonicalized
to positive zero to preserve the no-override scenario fingerprint.

The adapter reuses the H14 path's dimensionless sensitivity/cap semantics,
not its horizon, quantiles or median interpretation. The new signal has its
own H10 point-target contract rather than pretending that a point prediction
is an H14 median or a calibrated distribution. The existing mapping-policy
identifier retains its legacy H14 name; the internal signal separately
records the H10 adapter version and uncalibrated-point status.

No PI-to-USD/MT conversion occurs. Existing scenario freight-rate assumptions
remain scenario assumptions; the adapter is only their bounded regime input.
Sensitivity, cap and all other policy parameters remain supplied and unchanged.

## Orchestration, fallback and provenance

`decision.serving` performs selection before core evaluation. `/v1/decisions/charter`,
the shock endpoint and the TF-RC01 decision endpoint use this boundary.
The old historical replay endpoint retains its original H14 as-of behavior.
`GET /v1/freight/serving-signal` exposes selection metadata separately from
the unchanged H14 distribution endpoint.

Server construction is mandatory: a client-supplied internal signal is
rejected, not trusted as model evidence. The decision algorithm receives only
the validated signal. Its scenario count, seed 26006, policy weights, CVaR95,
strategy grid, Cost of Waiting, feasibility and voyage economics are untouched.
Signal and selection provenance are appended to the Decision Ledger notes.

Missing/corrupt artifacts, changed metadata/schema/dependencies, invalid input,
model exceptions and non-finite predictions return the original baseline
decision request with explicit `ML_INTERNAL_FALLBACK_TO_BASELINE` metadata.
An adapter incompatible with positive scenario cost bases also falls back.
Baseline decision-engine errors are not swallowed or replaced with fabricated
results. A failure of the underlying backend still uses the existing UI's
explicit reference-artifact fallback; the frontend never infers ML success.

Metadata includes serving mode, actual selected model/status, horizon, target
semantics, artifact/feature fingerprints, internal-only and rights status,
fallback status/reason, official status and warnings. Unknown fingerprints
on a fallback remain null. Fallback preserves any originally supplied baseline
signal; it does not invent a zero-valued forecast when none existed.

## Internal UI

Only the Intelligence page gains a restrained panel, rendered when backend
metadata explicitly says internal mode is enabled. It shows `INTERNAL ML`,
`Panamax H10 Ensemble`, the factual model flow and archived-input/rights
warnings. Fallback says the baseline path was retained rather than claiming
successful model selection. Private performance metrics are omitted.
The official H14 panels remain clearly separate and unchanged.

## TF-RC01 verification comparison

This is a synthetic scenario comparison, not market validation or savings.
One baseline/internal pair was run with the same unchanged reference request.

| Measure | Default baseline | Internal v6.4 |
| --- | ---: | ---: |
| Recommendation / fixation | FIX / 100% | FIX / 100% |
| Expected scenario cost USD | 2,116,732.162766 | 2,116,732.162766 |
| CVaR95 USD | 3,455,321.747864 | 3,455,321.747864 |
| Shortfall probability | 0.0214 | 0.0214 |
| Objective USD | 2,776,968.517550 | 2,776,968.517550 |
| Cost of Waiting, risk-adjusted USD | -1,066,154.695092 | -1,066,154.695092 |
| Expected WAIT minus FIX cost USD | 174,512.003834 | 174,512.003834 |
| Applied regime adjustment | 0 | 0 |

Default source: existing TF-RC01 assumptions, no regime override, official
H14 path retained. Internal source: frozen v6.4 on the archived old window;
log-return point output -0.11394624428328076, bounded dimensionless change
-0.107694078862483. These are archived input calculations, not fresh-test metrics.

TF-RC01 explicitly sets both regime sensitivity and cap to zero. Therefore
its identical decision and economics are required, not a failed demo.
Both scenario fingerprints are
`23652f9e5123e2e03a5f9d03e292ef55be2f62b0407db5628ea7284e4c88821e`.
Separate clearly synthetic tests verify nonzero user-supplied mapping policies
shift only the freight scenario input, preserving common random numbers.

## Test-checkpoint correction

The initial full verification found 478 passing tests and one failure out of
479: a freeze-phase test asserted that no private consumption receipt existed.
The authorized private evaluation had legitimately created it. The test now
asserts immutable freeze-time metadata without depending on private local
files. Existing isolated tests still prove durable one-use consumption across
processes. No receipt was deleted, reset, committed or modified.

Final verification: 38 new Python tests and five new rendered-UI tests bring
the total to **522 passing tests** (507 Python + 15 frontend). ESLint,
TypeScript, Next.js production build, Ruff and mypy (58 source files) pass.
`npm audit` reports zero vulnerabilities; `python -m pip check` reports no
broken requirements. The repository has no configured hosted CI workflow;
these are full local verification results.
