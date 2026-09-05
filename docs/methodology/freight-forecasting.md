# Freight forecasting methodology and data-readiness policy

> The implemented ML pipeline and current research-evaluation evidence are documented in
> [`ml-freight-forecasting.md`](ml-freight-forecasting.md).

## Phase C boundary

Phase C defines contracts, lineage, provider capabilities, deterministic
readiness, chronological evaluation, and research-only market-index forecast
execution. One CC BY 4.0 historical Panamax-index dataset and artifact are now
installed. The ML candidate lost to persistence, so its evidence status is
`BASELINE_WINNER`; it is not promoted as a production forecaster.

## Freight targets are not interchangeable

Every observation and forecast target must declare exactly one measure:

| Measure | Required unit | Currency |
|---|---|---|
| `VOYAGE_RATE_USD_PER_TONNE` | `USD_PER_METRIC_TONNE` | USD |
| `FIXTURE_RATE_USD_PER_TONNE` | `USD_PER_METRIC_TONNE` | USD |
| `TIMECHARTER_USD_PER_DAY` | `USD_PER_DAY` | USD |
| `MARKET_INDEX` | `INDEX_POINTS` | None |

No implicit conversion is permitted. A future conversion between daily hire,
voyage freight, fixture rates, or indices must use an explicit, versioned
methodology with its inputs and assumptions recorded in lineage.

## Source position

- **ENTERPRISE:** historical SAIL or Ministry charter fixtures are strategically
  desired but are not presently available in this repository.
- **LICENSED:** professional route and benchmark feeds are architecture-supported
  but may be acquired and used only with valid contractual rights. No commercial
  dataset is assumed to be free.
- **PUBLIC/RESEARCH:** legitimately reusable observations may be ingested only
  after source-specific licence and provenance verification.
- **SYNTHETIC:** prototype and test data only, visibly labelled and excluded by
  default from future forecasting inputs.

TideForge does not scrape the Baltic Exchange, bypass paywalls, automate access
to licensed systems, or fabricate enterprise fixtures.

## Dataset manifests and readiness

Every imported dataset requires a versioned manifest containing its provider,
licence, source reference, import time, observation period/count, measures,
route and vessel coverage, synthetic status, SHA-256, quality status,
limitations, and provenance. Dataset-version references let every
forecast identify the exact dataset version/hash, feature-set version,
forecast-contract version, model version, and training cutoff.

The readiness gate returns `READY`, `READY_WITH_WARNINGS`, or `NOT_READY` with
explicit reasons. It checks empty data, count/period mismatch, duplicates,
mixed targets, missing route coverage, source and licence gaps, synthetic
inconsistency, declared leakage risk, and configurable temporal coverage/gaps.
It never emits a composite “data quality percentage.” Synthetic percentage is a
descriptive composition measure only.

Default readiness configuration has no arbitrary minimum row count, no minimum
coverage beyond non-empty data, and no maximum-gap rule. Projects must select
and document `minimum_temporal_coverage_days` and `maximum_gap_days` based on the
target market, observation cadence, and intended horizon before model work.

## Chronological evaluation and leakage prevention

Future evaluation must use either a chronological holdout or rolling/walk-
forward procedure. The enforced order is:

```text
train end < validation start
validation end < test start
```

Random train/test splitting is prohibited. Observations and explanatory
features must have been available by the prediction as-of time. Revised or
published-later data must use its actual availability timestamp; future target
values, future fixtures, and features published after as-of are prohibited.

## Baseline and model-acceptance policy

Every future candidate must be evaluated against defensible baselines before it
can be accepted. Candidate classes may include:

- naïve last-value;
- seasonal naïve, only where seasonality is justified;
- SARIMAX;
- gradient-boosting models;
- advanced time-series models only where evidence supports their added
  complexity.

No candidate is presumed to win. Future forecast evaluation may use MAE, RMSE,
sMAPE or another carefully justified percentage metric, pinball/quantile loss,
and interval coverage. Metrics must be out-of-sample and reproducible.
Decision-level savings, service, and risk metrics belong to later phases.

## No-fake-accuracy policy

- No accuracy claim without a completed backtest.
- No fabricated MAE, MAPE, RMSE, loss, interval coverage, or confidence value.
- No claim of calibration before calibration has been measured.
- No synthetic backtest may be presented as real-market performance.
- Unknown model metrics and calibration metadata remain `null`.
