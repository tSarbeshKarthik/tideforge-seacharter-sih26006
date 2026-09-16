# Route-specific freight forecasting — v1

## Current serving status

**No authorized commercial fixture dataset or approved production route-rate
model is installed.** `POST /v1/freight/route-rate/forecast` therefore returns
`MODEL_REQUIRED`, with null point estimate, quantiles and model identity. This is
the intended deployed state. Nothing substitutes PI/HSI/SI/CI, voyage economics,
TF-RC01 assumptions or a test model for a missing freight-rate forecast.

The implementation supports the following governed path:

```text
REAL FIXTURES + historical planning snapshots + optional timestamped features
  → Phase 1 eligible dataset
  → point-in-time features
  → calendar rolling evaluation
  → strongest eligible baseline / candidate comparison
  → separate calibration
  → frozen final-test gate
  → registered approved baseline or champion
  → scoped USD/MT forecast
  → downstream optimization (a separate later phase)
```

Existing TF-RC01, H14, v6.4, v8, voyage economics and the v1 decision engine are
unchanged. This subsystem does not make FIX/WAIT/PARTIAL FIX decisions.

## Contracts and target

The Python contracts are in `domain/route_rate_forecasting.py`; implementation is
under `forecasting/route_rate/`. API and evaluation TypeScript mirrors are in
`packages/domain/src/route-rate-forecasting.ts`.

The target is the actual **concluded fixture freight rate in USD/MT**, subject to
the [Phase 1 contract](route-rate-data-contract.md). All production targets come
from Phase 1 training-eligible rows. No eligibility rule was relaxed. There is no
target imputation, currency conversion, gross/net conversion or index conversion.
Voyage operating cost is not market freight. COA targets must be agreed contract
rates, never subsequently realized voyage prices relabelled as earlier fixtures.

An explicit `TEST_ONLY` + `REFERENCE_DEMO` lane can consume Phase 1 records whose
only ineligibility reason is `SYNTHETIC_TARGET`. All other rights, revision,
commercial, availability and schema checks still apply. These records remain
ineligible in Phase 1 and cannot produce a production champion or approval.

Source IDs, manifests, historical planning snapshots and licenses remain
administrator-reviewed assertions. Schema validation cannot establish that a
source telling the system an observation is real is truthful. Neither endpoint
accepts caller-uploaded targets, artifacts, model paths or a test-runtime flag.

## Model scope and out-of-domain behavior

A scope explicitly lists route endpoint/version, vessel-class and commodity
segments, commercial basis, contract type, wet/dry quantity basis, quantity
bounds, fixing horizons, laycan lead/width bounds, training dates and minimum
support counts. Pooled models share only the declared commercial basis. SPOT and
COA are not silently pooled; a separate scoped model may support either.

Each trained segment records distinct training/test fixture counts and observed
quantity/horizon/laycan ranges. A pooled aggregate score cannot clear a sparse
segment. Statuses are SUPPORTED, SPARSE, OUT_OF_DOMAIN and NOT_VALIDATED. Requests
must satisfy both declared scope and observed segment support; otherwise serving
returns OUT_OF_SCOPE without a number.

Version 1 forecasts **one explicit fixing date** (`fixing_horizon_start ==
fixing_horizon_end`, `maximum_fixing_window_days: 0`). This is an explicit scope
restriction. Wider fixing windows return OUT_OF_SCOPE rather than implying that
a daily model has validated window-average rates or window-level intervals.
Different fixing dates can be assessed independently; choosing optimal charter
timing remains downstream optimization. No training or serving horizon is inferred.

Continuous feature values outside fitted training ranges receive explicit OOD
warnings. These warnings are distinct from hard contractual scope violations.
Missingness unseen during training, unseen categories, stale history and required
missing sources block the forecast. No numerical extrapolation is hidden.

## Point-in-time data and features

Dataset construction reuses deterministic Phase 1 revision resolution. It keeps
source/fixture/revision lineage, availability and rights; rejects incompatible
scope; records exclusions and a versioned semantic dataset fingerprint. Raw
upstream digests and ingestion timestamps remain provenance rather than semantic
target identity. Sorted canonical JSON, normalized integral numeric values and
UTC timestamps avoid LF/CRLF and JSON-formatting identity differences.

Every training example also requires a `HistoricalPlanningContext`: source
evidence for the route, class, cargo and laycan actually known at the forecast
origin. Its `feature_available_at` must precede or equal that origin. Later vessel
nominations cannot silently become historical inputs. Context and fixture
scope/quantity/laycan must agree. Duplicate contexts cannot increase support.

Core features include two lagged comparable rates, trailing mean/median,
recent change, dispersion, latest-observation age and support count, quantity,
fixing horizon, laycan lead/width, month/quarter and day-of-year sine/cosine.
Route, vessel class, commodity and commercial terms provide categorical effects.

Historical feature construction re-resolves revisions **at each forecast origin**,
excludes the target group, checks label availability and requires fixture dates
strictly before that origin. An amendment known later cannot rewrite an earlier
feature row. Evidence must also retain valid training rights at the actual
training run date; an old license valid at the historical origin is insufficient.

Optional typed adapters cover class-appropriate HSI/SI/PI/CI levels, bunker,
commodity, congestion, vessel availability, macro and route distance. They record
units, observed time, availability time, validity, route/class scope, source
reference, rights and synthetic classification. Monthly macro observations need
an explicit publication/availability timestamp. Distance requires both endpoints,
positive nautical miles and evidence; no geodesic fallback is introduced.

Features are selected only when available and valid at origin and permitted for
the mode. Index values retain INDEX_POINTS and never become target USD/MT. No
adapter fetches live data. If an optional source is absent, raw values remain
null. Fold-local preprocessing drops entirely absent columns; for missingness
actually observed in training, it uses training-fold medians plus explicit
missingness indicators. This is feature preprocessing, never target imputation.

## Temporal evaluation and leakage controls

`TemporalSplitConfig` defines a minimum calendar training period, expanding or
sliding window, validation length/folds, calibration length, final untouched test
length, embargo and evaluation end. No random train/test split exists.

Fold manifests record train/evaluation dates, distinct fixture groups and counts,
purged overlap counts, unavailable-label/origin exclusions, scope and dataset
fingerprint. Training labels must be available at the training cutoff. Forecast
origins must lie within their evaluation period. Fixture/revision groups never
cross a fold's train/holdout boundary. Shipments overlapping the holdout boundary
are conservatively purged, including COA-related future shipment exposure.

Encoders, medians, scaling and categories are fitted separately on each training
fold. The final fitted weights use only the pre-calibration training partition;
calibration and final test share those frozen weights. Later observations within
an evaluation period may enter subsequent lag features only after their actual
availability, as in a live rolling forecast. They never refit the frozen model.

Selection uses validation periods only. The candidate list, scope, feature
configuration, policy and seed are declared before evaluation. Calibration is
separate. The final test checks the frozen selection once and never retunes it.
Tests change final-period targets and verify that validation results and the
selection fingerprint remain unchanged.

## Baselines and candidates

Benchmarks are last comparable fixture with maximum age, trailing comparable
median with window/minimum support, seasonal route/class median with minimum
support, and pooled regularized Ridge with route/class effects. A baseline that
cannot predict every evaluation task is reported as incomplete and cannot win.
This prevents comparisons on selectively easy subsets.

Default supervised candidates are a separately declared Ridge specification and
`GradientBoostingRegressor`; three quantile boosters estimate P10/P50/P90.
Gradient boosting is the conservative tree-booster implementation in this version.
There are no neural networks. Targets, predictions and metrics stay in USD/MT:
**no log transformation or hidden back-transformation is used**. Nonpositive or
nonfinite predictions are unavailable, never clipped into plausible rates.

Mean-regression and persistence outputs are labelled MEAN (persistence assumes
the latest comparable rate remains the conditional central level). Trailing and
seasonal medians are labelled MEDIAN. Quantile P50 is distinct from a mean point
estimate and need not equal it.

## Uncertainty, calibration and metrics

The quantile bundle uses fixed, recorded gradient-boosting specifications.
Quantile crossing or nonpositive endpoints prevents interval serving. No interval
is derived from standard deviation or assumed normality.

Held-out conformalized quantile regression scores use
`max(predicted_p10 - actual, actual - predicted_p90)`. The correction uses the
finite-sample 80% order statistic, bounded below by zero. Repeated origins for one
fixture share the maximum group residual; they do not create independent support.
Intervals must pass minimum calibration support, coverage and width gates, then
the predeclared final segment coverage/width gate. Failure disables intervals;
point forecasts may remain eligible. No correction is refitted on the final test.

These are nominal central 80% **calibrated interval endpoints**, exposed through
the P10/P90 fields, plus quantile-regression P50. Temporal dependence and market
shifts mean there is no asserted distribution-free future coverage guarantee.
The report records measured pinball losses, coverage, width and segment results.

Point metrics are MAE, RMSE, median absolute error, valid positive-target MAPE,
directional agreement against the prior comparable observation, and sample count.
Distinct fixture counts are reported separately from forecast-task counts.
Missing metrics remain null. No regression metric is called “accuracy %”.

Method references: [scikit-learn gradient boosting](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.GradientBoostingRegressor.html)
and [Romano, Patterson and Candès, Conformalized Quantile Regression](https://arxiv.org/abs/1905.03222).

## Promotion and registry

The versioned default policy requires a material MAE improvement exceeding 2%
over the strongest eligible baseline, no overall RMSE degradation and no segment
MAE/RMSE degradation over 5%. Counts and interval gates are explicit configurable
policy fields, not claims that these defaults prove sufficient real-world data.
The final candidate must also beat the strongest complete baseline measured on
the final set. Failure rejects that frozen candidate; it does not trigger another
selection using final-test results.

If validation selects a baseline and its final evidence is sufficient, an eligible
real baseline can be served with BASELINE_WINNER status. ML is never forced.
Production approval also requires actual eligible non-synthetic targets,
OPERATIONAL_DECISION_SUPPORT training, valid training/inference rights, adequate
segment support, artifact integrity and dependency metadata. TEST_ONLY is never
production-approved, even when a candidate wins its synthetic comparison.

The registry is separate from PI/H14/v6.4/v8. Each entry records exact scope,
dataset/feature identity, training cutoff, report fingerprint, promotion/rights/
interval state, creation time, code version and Python/numpy/scipy/sklearn/
pydantic versions. Runtime validates versions exactly and will not use a model
before its approval/creation time or outside current rights.

Artifacts are validated JSON containing numeric coefficients, fitted encoder
state, acyclic tree arrays, private historical context and evaluation evidence.
Tree export verifies predictions against the installed sklearn implementation,
including its float32 traversal inputs. No pickle, joblib, eval or executable
object loading is used. Registry paths must resolve beside their registry and
size limits apply. Files are immutable: writers refuse to overwrite existing
artifacts/registries.

Semantic model identity and raw serialization SHA-256 are separate. Reformatting
an artifact preserves semantic identity but changes raw identity; an administrator
must explicitly update the archive digest. Runtime verifies both and never
silently waives a mismatch. This changes no existing v8 hash/governance rule.
Hashes detect change; trusted administrator installation remains necessary for
authenticity. See [scikit-learn persistence security](https://scikit-learn.org/stable/model_persistence.html).

## Offline training and installation

From `services/intelligence`, in the existing virtual environment:

```sh
python -m scripts.train_route_rate_model \
  --dataset /private/fixtures/input.json \
  --config /private/fixtures/training-config.json \
  --output /private/route-rate/model-version-001
```

The dataset JSON follows `TrainingInput`: version, source manifests/raw rows,
historical planning contexts and optional signal observations. CSV can first be
validated by Phase 1 ingestion; the training transport is normalized JSON.
Configuration follows `TrainingConfig`: scope, explicit mode/purpose, as-of,
calendar splits, features, candidates, promotion policy, seed and code version.
Use a recorded Git commit for real runs. No defaults invent a fixture source,
scope, split, purpose or seed. The output directory must be new/empty.

Ineligible/insufficient inputs produce a labelled validation report without an
approved artifact. Successful evaluation writes the report, numeric artifact and
registry; a written file alone does not imply approval. Real data/model packages
belong in private locations; repository `data/incoming/route_rate/` and
`data/artifacts/route_rate/` are ignored.

After actual production approval, an administrator may configure
`TIDEFORGE_ROUTE_RATE_REGISTRY=/private/.../registry.json` and
`TIDEFORGE_ROUTE_RATE_DATASET=/private/.../input.json`. The latter supplies current
governed history and optional signals for live feature generation. Without it,
only retained training history is available and may be stale. Malformed installed
sources fail explicitly; there is no reference-data fallback.

## API, readiness and test evidence

The forecast request extends the Phase 1 route request. Results echo that typed
request (as-of, fixing date, laycan, origin/destination, class, cargo and commercial
basis), plus point/quantiles, interval reason, model/dataset/cutoff/feature versions,
support, OOD warnings, rights, blocked reasons and reproducibility fingerprints.

Readiness separately reports eligible data, training-count readiness, evaluated
model presence, approved model presence and scope-specific serving readiness.
Before a model declares its own count threshold, training-count readiness uses
30 eligible comparable fixtures. This is an ingestion screening threshold only;
historical contexts, temporal windows and evaluation can still block training.
Model availability never establishes vessel/port operational clearance.

Tests use 420 explicitly synthetic fixtures, two routes, two vessel classes,
known seasonal/regime relationships, seeded noise and a future holdout. The
committed report lives under `tests/fixtures/route_rate/` and is labelled
`SYNTHETIC_PIPELINE_VALIDATION_ONLY`; it is not market validation, enterprise
evidence or a runtime model. Regenerate it with:

```sh
python -m tests.generate_route_rate_validation \
  --report tests/fixtures/route_rate/synthetic-validation-v1.json
```

That command exercises the real offline CLI path using temporary inputs/artifacts,
then removes them. Only the labelled report remains. Synthetic serving requires
an explicit internal test capability; neither an HTTP mode nor a registry file
can enable it in normal runtime. No test runtime artifact is committed.
