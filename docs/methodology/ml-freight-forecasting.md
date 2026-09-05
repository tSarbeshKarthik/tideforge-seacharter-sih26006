# ML freight forecasting methodology

## Evidence status

TideForge has one installed historical Panamax-index research artifact. Its
source is the CC BY 4.0 Mendeley Data version 1 dataset at DOI
[`10.17632/t76ckh2ygg.1`](https://doi.org/10.17632/t76ckh2ygg.1). The received
CSV is an `EXACT_SEMANTIC_MATCH` to the official workbook. Dataset readiness is
`READY_WITH_WARNINGS` and use is `RESEARCH_EVALUATION_ONLY`.

The result is not SAIL or enterprise evidence, not a licensed Baltic Exchange
production feed, and not a route freight-rate forecast. `PI` and every output
remain `INDEX_POINTS`; no conversion to DBCT→Paradip USD/MT exists.

## Target and horizon

Two distinct formulations are evaluated:

1. future level: `PI(t + 14)`;
2. future log return: `log(PI(t + 14) / PI(t))`.

The horizon is exactly 14 target-series observations, not 14 calendar days.
The two native metric scales are not compared to select a formulation.

## Eligible history and point-in-time policy

All 1,749 valid PI observations from 2012-08-01 through 2019-07-31 are used in
feature construction. The importer accepts the source’s reverse chronological
order and sorts it deterministically. CTI’s 846 nulls remain null; DTI and CTI
are excluded rather than causing blanket complete-case deletion.

Monthly World Bank features are model-available on the first day of the next
month. The latest value whose `available_at` is no later than each prediction
date is selected. Because the index source has dates but no intraday
publication timestamps or revision history, HSI/SI/CI cross-index features are
lagged by at least one observation. The non-overlapping 2021–2026 WTI CSV is
not used.

## Predeclared feature variants

- `PI_HISTORY_ONLY` (`freight-pit-v1`): current PI, lags 1/2/3/5/7/14/21/30,
  log changes, rolling means/volatility, month, and weekday.
- `DRY_BULK_CROSS_INDEX`: Variant A plus lagged HSI/SI/CI at 1/2/5/14.
- `EXTERNAL_MACRO`: Variant B plus point-in-time-safe World Bank Brent and
  Australian coal. Australian coal is an explanatory market feature, not a
  coking-coal target.

Only deterministic scikit-learn gradient boosting with the fixed 40/80 tree
candidate set and seed 26006 is evaluated. No LightGBM repair, neural network,
or post-test tuning is introduced.

## Chronology, development selection, and final isolation

Development uses expanding walk-forward validation, 28-observation validation
windows, and a 14-observation embargo between every training and validation
window. Each formulation chooses the lowest aggregate development MAE among
the six predeclared variant/estimator candidates.

The frozen development winners were:

| Formulation | Variant | Estimators | Development observations | MAE |
|---|---|---:|---:|---:|
| Future level | `EXTERNAL_MACRO` | 80 | 1,484 | 203.443420 index points |
| Future log return | `PI_HISTORY_ONLY` | 40 | 1,484 | 0.167017 |

Only after both configurations were frozen did one shared `FinalTestGuard`
permit access to the final chronological holdout. Both frozen formulations were
then evaluated in that single access event. The final 56 predictions start on
2019-04-23 and their targets end on 2019-07-31. The final training cutoff is
2019-04-18. These results were never fed back into selection.

## Baselines and final results

Level baselines are persistence, expanding historical mean, simple momentum,
and rolling-14 mean. Return baselines are zero return, expanding historical
mean return, and recent momentum return. Promotion uses the lowest-MAE baseline
and requires at least 1% relative improvement.

### Future level (`INDEX_POINTS`)

| Candidate | MAE | RMSE | sMAPE |
|---|---:|---:|---:|
| Persistence | 301.0000 | 414.1268 | 20.0819 |
| Historical mean | 483.5868 | 614.2569 | 35.0155 |
| Momentum | 355.0929 | 443.8460 | 24.3061 |
| Rolling mean 14 | 340.5421 | 477.5148 | 22.5221 |
| Frozen gradient boosting | 357.9065 | 502.0471 | 23.9069 |

The ML MAE is 18.9058% worse than persistence.

### Future log return

| Candidate | MAE | RMSE | sMAPE |
|---|---:|---:|---:|
| Zero return | 0.203383 | 0.267532 | 200.0000 |
| Historical mean return | 0.202407 | 0.266487 | 191.1475 |
| Momentum return | 0.255278 | 0.319608 | 139.9223 |
| Frozen gradient boosting | 0.219547 | 0.280922 | 175.1613 |

The ML MAE is 8.4681% worse than historical mean return. sMAPE is reported
because it is defined, but it is unstable near zero returns and is not treated
as a generic accuracy percentage.

The promotion decision is therefore **`BASELINE_WINNER`**.

## Probabilistic evaluation

Five independent quantile-loss models produce p10/p25/p50/p75/p90. Crossing is
repaired only by sorting the five predictions, as predeclared.

| Formulation | Mean pinball loss | Empirical p10–p90 coverage | Mean p10–p90 width |
|---|---:|---:|---:|
| Future level | 140.720392 | 0.607143 | 554.734636 index points |
| Future log return | 0.081316 | 0.678571 | 0.453616 |

Coverage is measured on the untouched holdout. It is evidence, not a claim that
the intervals meet an external calibration target.

## Artifacts and API

The model registry pins SHA-256 checksums for the serialized model and final
level evaluation. Runtime verifies both before deserialization. The API exposes
the DOI, CC BY 4.0 licence, training cutoff, promotion status, limitations,
point estimate, and all five index-point quantiles.

Because the dataset ends in 2019 and a future 14th observation date cannot be
invented, this artifact serves only the 56 archived final-holdout as-of feature
snapshots. It is a reproducible historical research forecast/replay, not a live
market forecast. Unsupported identities, horizons, or as-of dates fail closed.
The output boundary remains `FREIGHT_MARKET_REGIME_SIGNAL`, with
`route_rate_conversion_permitted=false`.

Required attribution: Totakura, Bangar Raju (2020), “baltic dry index freight
rates47”, Mendeley Data, V1, DOI 10.17632/t76ckh2ygg.1, CC BY 4.0.
