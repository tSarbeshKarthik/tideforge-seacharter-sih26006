# Internal Panamax v8 — extended-history point model

Status: `INTERNAL_V8_EXTENDED_HISTORY_POINT`. Internal-only, usage rights unresolved.
Official/default status remains `BASELINE_WINNER`. This is not an official ML
winner, a pristine lockbox result, production evidence or an actual charter instruction.

## Narrow approval and prior reproduction record

The complete supplied v8 package originally failed its reproduction gate. PI's
point metrics agreed closely and its final family remained RandomForest, but
probabilistic coverage and some nested-fold selections differed. The supplied
dependency list was unpinned; dependency differences are a possible explanation,
not a proven cause. No version search, tuning or benchmark rerun was performed
for this integration. The user explicitly approved only the reproduced PI point
forecast on 2026-09-08.

The following is the **previous independent reproduction**, not a new evaluation
of this full-history refit. All errors are dimensionless PI H10 log-return errors;
directional agreement is a sign-agreement measure, not regression “accuracy”.

| Previous PI metric | Supplied | Independently reproduced |
| --- | ---: | ---: |
| MAE | 0.11159784466151186 | 0.1115820211812754 |
| RMSE | 0.14901510471771143 | 0.14899357470785948 |
| Directional agreement | 67.361111% | 67.187500% |
| Zero-return baseline MAE | 0.1217035793266828 | 0.1217035793266828 |
| Historical-mean baseline MAE | 0.1215470099997207 | 0.12154700999972073 |
| P10–P90 empirical coverage — **NOT APPROVED** | 88.715278% | 84.027778% |

`POINT_FORECAST_REPRODUCED` means the explicitly accepted close agreement, **not
bit-identical metrics**. The two baselines reproduced exactly at reported
precision (historical mean differs only at floating-point roundoff).

`PROBABILISTIC_CALIBRATION_NOT_REPRODUCED` remains recorded: coverage differs by
4.6875 percentage points. The supplied PI residual half-width was
0.21847850085226206 versus 0.19385896377713896 reproduced. Neither width nor any
v8 P10/P90 distribution is installed or served. These are discrepancy records,
not approved model capabilities.

The benchmark remains `RETROSPECTIVE_LOCKBOX_NOT_PRISTINE`. Its final segment was
already consumed during the previous audit. This change does not reuse it for
selection, report new out-of-sample scores or tune against it. A single fixed
full-history PI refit is solely an archived inference artifact. v6.4 remains the
cleaner frozen-before-evaluation evidence-oriented model; its evaluation,
manifest, feature implementation, artifact and fallback role are unchanged.

## Provenance and artifact

The non-sensitive registry is
`data/reference/freight/internal_v8_point_registry.json`. It records complete
hyperparameters, dependencies, source and implementation hashes, feature order,
training dates, scope, rights and reproduction status. It is separately hard-pinned
by the runtime and protected against platform newline changes by `.gitattributes`.

| Input/output | SHA-256 |
| --- | --- |
| Teammate ZIP | `6f413c7fda170e2a9b191e75da798a3d11416ffe3327d06b65947f7d0b4a92f0` |
| Audited v8 source | `6f496ff9529dc6cd3c515d3af080d83a1d1407459e15d9972e0ce3974acef147` |
| Extended four-index CSV | `635d4d59355e3829c3c43942d7a89994a00ce80474e859968348ba0b08472c2b` |
| TideForge PI numeric forest | `a8585ee71afd9919579b09ae4b6a3bb67b3fc5af51e5dc1e192c356fe59ec7f0` |
| Private archived 61-observation window | `8b4b20ec43a4402575e0c4cbcd85f0010d16882b39f44514a0cb7d461c996565` |

The CSV contains 3,146 unique, chronological, complete observations from
2012-08-01 through 2025-03-20. Its extended origin/licence is **not established**.
Agreement with the older Mendeley data does not transfer its CC BY 4.0 licence
to the extension. No Baltic, SAIL or enterprise provenance is claimed. Raw data,
ZIP, reproduction working files, local model and local inference window remain
ignored under `data/incoming/`; none are committed or published. The source
filename is not proof of official index provenance. Publication timestamps are
unknown, not backfilled as verified facts.

`scripts/provision_internal_v8.py` reads only the pinned CSV and source member
from the pinned ZIP; it hashes the source without executing it. It never reads
or deserializes the supplied joblib. One RandomForest is fitted for PI only:
180 trees, minimum leaf size 5, maximum feature fraction 0.8, seed 42, `n_jobs=2`,
other parameters exactly recorded in the registry. No scaling or macro branch
is enabled. HSI/SI/CI are input series, not served or fitted model targets.

The locally generated artifact is `data/incoming/internal_models/v8/point_forest.npz`:
numeric tree arrays only, loaded with `allow_pickle=False`, hard-pinned before
reading. Tree shape, index ranges, finiteness, acyclicity and 180-tree PI scope
are checked. No external pickle/joblib is trusted. Forest inference matches
sklearn's float32 input comparisons; serialization parity was checked against
all 2,884 fit rows and the latest window within absolute tolerance 1e-14. This is
implementation parity, **not** out-of-sample model evidence.

Offline refit dependencies were Python 3.12.10, NumPy 2.5.2, pandas 2.3.3,
scikit-learn 1.9.0 and SciPy 1.18.1. Pandas was isolated for provisioning and is
not a new application runtime dependency. The entry point is
`python -m scripts.provision_internal_v8` from `services/intelligence`, in that
exact provisioning environment. It refuses existing output directories or
registries, preventing accidental refits/overwrites. Do not rerun it to tune or
reproduce the benchmark. Deployment to another authorized internal machine
requires the matching private artifact/window through an approved private
channel; an ordinary clone deliberately falls back when they are absent.

## Features, dates and CI safeguards

Exactly 28 ordered features: log differences at lags 1/5/10/20/60 for each of
HSI/SI/PI/CI (20), sample standard deviation of PI daily log returns over
10/20/60 observations (3), PI-minus-HSI/SI/CI log spreads (3), and day-of-year
sine/cosine with denominator 365.25 (2). DTI, CTI, raw levels, future labels and
CMO/WTI features are excluded. The ordered-schema fingerprint is
`31bba38543c3e8080d7dbba5ca2d2de31604a37aed81a26720aefac3fba2e0b5`.
The separate pipeline version identifies v8's CI handling despite feature names
matching v6.4. Serving verifies implementation hashes, not just feature names.

The exact audited pandas rolling implementation was used for fitting. Native
runtime features matched every source row within 1e-12 with the same unavailable
mask; predictions also matched on the shortened 61-row runtime window. The PI
target is `log(PI[t+10] / PI[t])`. The original shared complete-case filter still
requires all four target columns to be available before fitting PI; this does
not fit other models. Embargo remains documented as 10 from the prior benchmark;
the full-history refit does not introduce a new split or holdout evaluation.

The supplied file contains 44 non-positive CI observations, minimum -372 on
2020-03-09, within 2020-01-31 through 2020-05-14. These are file-audit findings,
not independently verified explanations of real market behavior. Non-positive
CI logs remain unavailable; no positive floor is invented. CI lag returns,
PI/CI spread and the shared CI target with absolute log magnitude greater than
2.0 become unavailable. The audited full frame quarantines 150 such cells;
shared complete-case filtering leaves 2,884 training examples. Other raw indices
are not changed. Invalid latest features fail closed rather than selecting an
undisclosed earlier observation.

Last training origin is 2025-02-21; its H10 target is available at the archived
cutoff 2025-03-20. The final observation follows a 14-calendar-day gap from
2025-03-06. H10 counts supplied published observations, not calendar/business
days; no future target date is inferred. End-of-session UTC availability is an
explicit archival assumption, not a verified source publication timestamp.
Requests before that assumed availability cannot receive v8.

## Serving, clipping and fallback

Server-only `TIDEFORGE_INTERNAL_ML_MODEL` accepts exactly `off`, `v64`, `v8`.
Default/unset is off unless the legacy `TIDEFORGE_INTERNAL_ML_V64=true` is set.
An explicitly set new selector wins, including `off`. Invalid values are rejected
explicitly (503 on the serving-signal endpoint), never silently interpreted.
No persistent environment setting was changed during this implementation.

v8 supplies only a dimensionless point signal to the existing
`H10_EXPM1_CLAMP_V1` adapter. Policy sensitivity/cap, Monte Carlo assumptions,
common random numbers, Cost of Waiting, CVaR95 and strategy objective are unchanged.
The adapter is **not** PI-to-USD/MT conversion. Monte Carlo uncertainty and its
scenario cost percentiles are separate from v8 model uncertainty.

The training envelope is max absolute PI target on fit rows,
`0.6706462312691075`. Raw predictions are clipped symmetrically only to this bound.
API metadata always includes `raw_prediction`, `served_prediction`,
`prediction_clipped`, `training_envelope`; any clip also adds
`V8_POINT_PREDICTION_CLIPPED` to warnings and shows the values in the internal UI.
The installed latest raw/served value is `0.0581619258400636`, not clipped;
bounded dimensionless change is `0.05988660484479759`.

Missing/corrupt artifact or registry, source/feature drift, dependency mismatch,
invalid/insufficient input, non-finite prediction and incompatible scenario
bounds fail closed. v8 falls back to valid frozen v6.4, then the original baseline:
`V8_INTERNAL_FALLBACK_TO_V64` / `V8_INTERNAL_FALLBACK_TO_BASELINE`. Metadata names
the **actually served** model and retains the requested v8 selector and failure
reason. v6.4 remains untouched and usable without any v8 private files.

The existing Intelligence internal-model panel alone adds archived point-only
metadata, approximate reproduction status, `RETROSPECTIVE_LOCKBOX_NOT_PRISTINE`,
disabled intervals and honest fallback/clipping states. No private benchmark
percentages are marketed in the UI. Landing, layout, CSS, navigation, and other
operational surfaces are unchanged. Default/v6.4 rendering remains unchanged.

## TF-RC01 three-mode smoke comparison

These are **SYNTHETIC / SCENARIO_ASSUMPTION** decision-engine results, not realized
savings or real charter instructions. No objective or scenario was tuned.

| Mode / forecast source | H10 PI log-return | Bounded regime signal | Applied adjustment | Decision |
| --- | ---: | ---: | ---: | --- |
| off / official `BASELINE_WINNER` registry | not provided | not provided | 0 | FIX 100% |
| `PANAMAX_PI_H10_V6_4_FROZEN` | -0.11394624428328076 | -0.107694078862483 | 0 | FIX 100% |
| `PANAMAX_PI_H10_V8_EXTENDED_POINT` | 0.0581619258400636 | 0.05988660484479759 | 0 | FIX 100% |

The official registry ID remains `gradient-boosting-panamax-pi-h14` with
`BASELINE_WINNER` status; its ID is not a claim that gradient boosting won.
The off path injects no H10 signal; its existing H14 contract is not mixed with
H10 returns. All three produce exactly the same:

| TF-RC01 scenario quantity | All three modes |
| --- | ---: |
| Expected scenario cost USD | 2,116,732.1627660645 |
| CVaR95 cost USD | 3,455,321.747863965 |
| Supply shortfall probability | 0.0214 |
| Waiting minus fixing expected cost USD | 174,512.00383414203 |
| Risk-adjusted value of waiting USD (negative favors FIX) | -1,066,154.6950921952 |
| Selected objective USD | 2,776,968.5175503297 |

TF-RC01 sensitivity **and** adjustment cap are both zero. Hence the different
signals do not change any sampled cost/risk or recommendation. Scenario
fingerprint is identical:
`23652f9e5123e2e03a5f9d03e292ef55be2f62b0407db5628ea7284e4c88821e`.
The remaining Cost of Waiting decomposition is also identical: expected benefit
730.7245691796146 USD; downside 175242.72840332164 USD; downside-tail exposure
388576.00248087285 USD; capacity/schedule penalty difference 406805.58040721016 USD.

## Verification

Preflight: clean synchronized main at
`29d00bc9741c3e1192de5124bce91720ec33eaa4`; 551 passing tests (507 Python + 44 frontend).
Focused tests use clearly labelled synthetic fixtures, not private market data.
They cover selectors, exact scope/features, CI handling, clipping, provenance,
non-executable serialization and sklearn parity, invalid inputs/artifacts,
fallback, API guards, unchanged risk parameters, baseline/v6.4 integrity and UI.
Full verification includes ESLint, TypeScript, frontend tests, build, Ruff, mypy,
Python tests, npm audit and pip check. No benchmark is rerun as part of verification.

Final result: **630 tests passed (581 Python + 49 frontend)**, including 74 new
Python cases and 5 new frontend cases. ESLint, TypeScript, production build,
Ruff and mypy (61 source files) passed. npm audit reported zero vulnerabilities;
pip check reported no broken requirements. All private inputs and derived
artifacts remain ignored. The official registry, v6.4 frozen files, decision
engine, policy/shock definitions, landing and operational styling retain their
preflight identities.
