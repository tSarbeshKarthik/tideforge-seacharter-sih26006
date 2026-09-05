# ML freight forecasting methodology

## Current evidence status

The forecasting software is implemented, but no real freight target dataset is
installed. As of 2026-09-05, `data/incoming/friends/` contains no notebook,
Pink Sheet workbook, WTI CSV, or `BDI_data.csv`. The checked-in model registry
therefore reports `TARGET_DATA_BLOCKED`; no model was trained, no final holdout
was consumed, and no market-performance or calibration metric exists.

Incoming files are untrusted until source and use rights are resolved. They are
gitignored, and raw data is never promoted merely because its columns parse.

## Target semantics

The initial target design is the Panamax market index series identified as
`PI`. It is a market-state signal in `INDEX_POINTS`, not a DBCT-to-Paradip
route quote, P9 assessment, SAIL fixture, or USD/metric-tonne rate. TideForge
does not implement an index-to-route-rate conversion.

Two separate 14-observation formulations are supported:

1. `FUTURE_INDEX_LEVEL`: predict `PI(t + 14)`.
2. `FUTURE_LOG_RETURN`: predict `log(PI(t + 14) / PI(t))`.

Fourteen means 14 target-series observations. It does not mean 14 calendar
days. Both formulations must be evaluated and reported in their native units;
TideForge does not select a formulation because one metric looks numerically
smaller.

## Freight target rights gate

A candidate such as `BDI_data.csv` cannot enter training until its existing
dataset manifest and supplementary rights record establish:

- provider and original source reference;
- licence/use basis and intended use;
- supplier identity and redistribution permission;
- exact SHA-256 checksum and coverage;
- `PI` column semantics as a market index;
- non-unknown, non-synthetic provenance.

Unknown provenance or licence blocks all training. A separately authorized
`RESEARCH_EVALUATION_ONLY` record can produce only research-labelled evidence.
It can never be represented as production, enterprise, SAIL, or
Baltic-licensed performance.

## Supplied-notebook audit

`SeaCharterAI_v2 (2).ipynb` was not present, so its cells and historical metrics
could not be independently audited or imported. The supplied task brief reports
the following concepts as useful research input: lagged index features,
returns, rolling volatility, seasonality, persistence/zero-return baselines,
expanding validation, a 14-observation embargo, and an untouched final test.
Those ideas were reimplemented as native tested modules; notebook code and
metrics were not copied.

The brief also identifies a material notebook mapping defect: positional logic
treated column 3 as Brent and column 6 as Australian coal. For the expected
`Monthly Prices` schema, the mapping is period 0, Brent 2, WTI 4, Australian
coal 5, and South African coal 6. The importer resolves exact semantic labels
and also asserts the expected schema positions, so either the old mapping or a
future column shift fails loudly.

The reported notebook result that nested LightGBM did not convincingly beat a
zero-return baseline is historical exploratory context only. It is not a
TideForge metric.

## World Bank Pink Sheet ingestion

The workbook importer requires the `Monthly Prices` sheet, exact dataset title,
an explicit update date, exact commodity labels, original units, and numeric
monthly rows. It records the source identity, official commodity-markets
reference, SHA-256, row coverage, monthly frequency, units, and update date.

At minimum it extracts Brent and Australian coal; it also validates WTI and
South African coal to protect the adjacent-column mapping. Australian coal is
an external market feature only. It is not relabelled as coking coal.

World Bank open datasets default to CC BY 4.0 with additional terms unless a
dataset says otherwise. The received file must still be checked for an
exception before promotion. No workbook was present, so the stated September
02, 2026 update date has not been independently verified in this checkout.

## Point-in-time availability

A monthly value is observed for its month but becomes feature-available only
at 00:00 UTC on the first day of the following month. Thus a January average
cannot be used for a January 5 prediction and first becomes usable on February
1. Feature construction always selects the latest observation whose
`available_at` is no later than the prediction date. It skips early examples
until every configured external series has a value, preserving a stable feature
schema without invented imputation.

## WTI ingestion and overlap

The WTI importer requires exactly `observation_date,DCOILWTICO`, validates
unique ISO dates and finite numeric values, and preserves blank or `.` entries
as unknown. It performs no forward-fill, so it cannot bridge weekends or
arbitrary gaps silently. Because the CSV lacks publication timestamps, each
valid daily observation becomes usable on the next UTC day. A separate guard
rejects use when target and WTI coverage do not overlap.

The brief reports that the expected WTI file begins in September 2021 while the
old target ends in July 2019. If confirmed, those inputs have no overlap and WTI
must be excluded. The CSV alone does not establish publisher or licence; an
accompanying provenance manifest is required.

## Feature set

`freight-pit-v1` contains only compact point-in-time features:

- current index level and level lags 1, 2, 3, 5, 7, 14, 21, and 30;
- log changes over 1, 2, 3, 5, 7, and 14 observations;
- rolling means and historical return volatility over 5, 14, and 30 observations;
- cyclic month and weekday indicators;
- latest available external-series values after their availability rules.

Each supervised row records prediction and target positions/dates. Targets are
created exactly 14 observations ahead. Duplicate or nonchronological target
history is rejected.

## Baselines

Index-level evaluation includes persistence, expanding historical mean, simple
momentum, and a rolling-14 mean. Return evaluation includes zero return,
expanding historical mean return, and recent momentum return. Promotion always
compares the candidate to the lowest-MAE applicable baseline, not merely to a
convenient baseline.

## Gradient-boosting models

The installed serious ML candidate is deterministic scikit-learn gradient
boosting with a compact fixed tree configuration and time-aware selection only
between 40 and 80 estimators. The random seed is recorded and CPU results are
reproducibility-tested. Separate quantile-loss models produce p10, p25, p50,
p75, and p90.

LightGBM 4.7 and 4.6 were licence-compatible (MIT) but their official Windows
wheels could not load `lib_lightgbm.dll` on the available SIH host. They were
therefore not committed as a broken runtime dependency. Neural networks,
exhaustive tuning, GPU infrastructure, SARIMAX, and unrelated model families
were intentionally excluded.

## Chronological selection and embargo

Development uses expanding walk-forward folds. For every fold, the distance
between the exclusive training end and validation start equals the 14-
observation forecast horizon. The final chronological holdout is separated from
the final development fit by the same embargo.

Estimator count is chosen exclusively from development folds. A stateful guard
allows the final test to be consumed once per experiment run. Only after model
configuration is frozen are the candidate, every applicable baseline, and five
quantile models evaluated on that holdout. Final-test results cannot feed back
into model selection.

## Metrics, probability, and promotion

Deterministic evidence records observation count, MAE, RMSE, and sMAPE where its
denominator is defined. Return forecasts remain in log-return space.
Probabilistic evidence records mean pinball loss, empirical p10-p90 coverage,
and mean p10-p90 width. A forecast is never called calibrated unless coverage
has been measured out of sample.

Crossing quantiles are repaired by sorting the five predictions; the artifact
and methodology identify this monotonic repair. Promotion is one of
`ML_WINNER`, `BASELINE_WINNER`, `NO_CLEAR_IMPROVEMENT`, or
`INSUFFICIENT_EVIDENCE`, using a documented 1% relative-MAE threshold. ML is
never promoted merely because it is ML.

## Reproducible artifacts and explainability

A completed final evaluation artifact must contain data identity/version/hash,
target and horizon, train/validation/test dates, model and feature versions,
seed, all baseline and model metrics, relative performance, promotion status,
target-use status, limitations, and the one-use final-test marker. No artifact
is generated while target data is blocked.

Global tree feature importance and per-forecast local association rankings are
available. Local rankings combine learned feature importance with deviation
from the training mean; they are explicitly not SHAP values and neither output
is evidence of causality.

## API and optimizer boundary

`POST /v1/freight/forecast` accepts dataset/model identity, target series and
measure, vessel class, timezone-aware as-of timestamp, and observation horizon.
The current response is `TARGET_DATA_BLOCKED` with null forecast values,
`INSUFFICIENT_EVIDENCE`, `NOT_ASSESSED` calibration, and propagated source
limitations. Invalid PI route-rate or non-Panamax semantics are rejected.

An eventual PI forecast may cross into scenario/optimization code only as
`FREIGHT_MARKET_REGIME_SIGNAL`. TF-RC01 remains synthetic and unchanged. No
index point is converted into USD/metric-tonne economics without a separate,
versioned, evidence-backed mapping model.
