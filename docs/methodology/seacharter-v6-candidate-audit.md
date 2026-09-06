# SeaCharter v6 candidate audit

## Status and boundary

`PANAMAX_PI_H10_V6_3_EXPERIMENTAL` is an
`EXPERIMENTAL_RESEARCH_CANDIDATE`. Every corrected result below is a
`RETROSPECTIVE_RESEARCH_ESTIMATE` and `NOT_FRESH_PROMOTION_EVIDENCE`.
It is not served by the forecast API, is not consumed by the decision engine,
and does not change TideForge's governed H14 `BASELINE_WINNER`.

The source dataset is the CC BY 4.0 Mendeley Data version at DOI
`10.17632/t76ckh2ygg.1`. It is open research evidence, not a licensed Baltic
Exchange production feed. PI remains a Panamax market index in index points;
it is not DBCT→Paradip USD/MT or SAIL evidence.

## Package and data audit

The file `SeaCharterAI_v6_FROZEN_v6.adding` is a valid ZIP despite its extension.
It is classified `UNTRUSTED_EXTERNAL_ZIP`, is 34,924,281 bytes, and has SHA-256
`9866568e2aed837820eced658acaf89ffbb92a41f07cc0b083ff336fcd8f620b`.
The audit streamed member hashes without extracting or deserializing either
joblib file.

| Member | Bytes | SHA-256 |
|---|---:|---|
| `seacharter_v6.py` | 9,515 | `9d700096e2ce70402e8d4eae400bff4a3fb1370f3e6dbe012c46282175112cf9` |
| `SeaCharterAI_v6_FINAL.ipynb` | 13,132 | `371cb367556557772d7c5c8bdf7788e906666b6e8fc24db417ca49f2270f537c` |
| `BDI_data.csv` | 68,362 | `38f43ae99bbf7e3b65af7ee5470905a5868ddd3752c143fc97087bf82a6d55f9` |
| `CMO-Historical-Data-Monthly.xlsx` | 586,735 | `9fdcfa8a2aed9a1bb545a10c1a5ce036c6a0acd4766f450424ca800b4b5a0225` |
| `final_test_metrics.csv` | 924 | `437acfe68018677ff7ab7a52b0c8302daf2eac18739cd4b8eb26b34883d69753` |
| `SeaCharterAI_v6_README.md` | 5,278 | `35cad530602eafea72715b2df56e045186a5626bed1cd2c4bb8cd840565b842d` |
| each duplicate `seacharter_v6.joblib` | 48,234,116 | `1ab6d0e9585cd75faa25c819f700e616871a95f9efdebe5e862f97b8e5cc4e08` |

The BDI hash exactly matches TideForge's previously validated semantic copy of
the Mendeley dataset. The CMO hash exactly matches the already approved World
Bank Pink Sheet workbook. CMO is nevertheless frozen off for this candidate.

## What v6.2 changed and what was reproduced

The supplied v6.2 replaced per-fold winner selection with a validation-weighted
ensemble of Ridge, Random Forest, Extra Trees, and HistGradientBoosting. Each
weight is proportional to inverse MAE on an embargoed inner validation window;
the weights are then averaged across four outer folds. The source uses random
state 42, a 10-published-session target, and a 10-session embargo.

TideForge reconstructed this calculation from source and CSV, without loading
the supplied joblib or trusting `final_test_metrics.csv`. Under the repository's
scikit-learn 1.9.0 environment, the PI result is:

| Metric | Supplied v6.2 | Independent reproduction |
|---|---:|---:|
| MAE | 0.1403385974 | 0.1407558683 |
| RMSE | 0.1957892300 | 0.1957635927 |
| Directional accuracy | 58.426966% | 58.426966% |
| Zero-return MAE | 0.1523554710 | 0.1523554710 |
| P10–P90 coverage | 67.415730% | 67.415730% |
| Mean interval width | 0.3046093403 | 0.3014527542 |

The reproduced MAE improvement over zero return is 7.61%, versus the supplied
7.89%. This is not a material discrepancy. The package specifies only
`scikit-learn>=1.4`, so exact tree-ensemble numerical reproduction is not pinned;
direction and coverage reproduce exactly. This audit is labelled
`V6_2_RETROSPECTIVE_REPRODUCTION` and is not a TideForge final test.

## Confirmed CTI bug

The source comment says CTI is never required or used, but the implementation does
the following:

1. Copies all raw columns into dataframe `x`, including CTI.
2. Defines `cols` as HSI, SI, PI, CI and DTI, omitting CTI.
3. Excludes `Date`, `cols`, targets and CMO columns, again omitting CTI.
4. Automatically selects every column not in `excluded`.

Raw `CTI` therefore becomes the first generated feature. Its 846 missing values
then reduce the feature-complete history to 903 rows and the target-complete
history to 893. The exact defective v6.2 feature list is:

```text
CTI,
HSI_r1, HSI_r5, HSI_r10, HSI_r20, HSI_r60,
SI_r1, SI_r5, SI_r10, SI_r20, SI_r60,
PI_r1, PI_r5, PI_r10, PI_r20, PI_r60,
CI_r1, CI_r5, CI_r10, CI_r20, CI_r60,
DTI_r1, DTI_r5, DTI_r10, DTI_r20, DTI_r60,
PI_vol10, PI_vol20, PI_vol60, PI_HSI, PI_SI, PI_CI,
sin_doy, cos_doy
```

This is a real feature-contract defect, not merely a documentation problem.

## Corrected v6.3 candidate

The corrected builder uses an allow-listed engineered schema and rejects every
raw column: `Date`, HSI, SI, PI, CI, DTI and CTI. CTI cannot enter the schema.
CMO is disabled. The retained 33 features are lagged returns for HSI, SI, PI, CI
and DTI at 1/5/10/20/60 sessions, PI volatility over 10/20/60 sessions, three
PI cross-index log spreads, and sine/cosine day-of-year terms.

DTI means Baltic Dirty Tanker Index in index points. It is used only through
same-date lagged returns. The source has no intraday publication timestamp or
revision history, so this use remains retrospective research only and cannot be
upgraded to production evidence without better point-in-time metadata.

No models or hyperparameters were added or tuned. The architecture remains:

- Ridge: `alpha=10`, standardized inputs;
- Random Forest: 300 trees, minimum leaf 5, `max_features=0.8`;
- Extra Trees: 300 trees, minimum leaf 4, `max_features=0.8`;
- HistGradientBoosting: learning rate 0.04, 12 leaves, L2 2;
- inverse-inner-validation-MAE ensemble weights;
- random state 42 and deterministic single-worker execution;
- four expanding outer folds, 40-session inner validation, 60-session outer
  validation, and a 10-published-session embargo at every boundary.

The source has 1,749 valid PI observations. After the 60-session feature history,
1,689 origins are feature-complete; after the 10-session target shift, exactly
1,679 are target-complete. Origins span 25 October 2012 through 17 July 2019.

## Retrospective nested evaluation

| Fold | Train end | Validation period | MAE | RMSE | Directional |
|---:|---|---|---:|---:|---:|
| 1 | 2017-01-17 | 2017-02-01–2017-04-27 | 0.133194 | 0.159748 | 55.00% |
| 2 | 2017-04-27 | 2017-05-15–2017-08-07 | 0.142543 | 0.167226 | 41.67% |
| 3 | 2017-08-07 | 2017-08-22–2017-11-14 | 0.110091 | 0.140820 | 55.00% |
| 4 | 2017-11-14 | 2017-11-29–2018-02-28 | 0.100068 | 0.123674 | 65.00% |
| Aggregate | — | all 240 validation observations | 0.121474 | 0.147867 | 54.17% |

The worst fold is fold 2: MAE 0.142543, RMSE 0.167226 and directional accuracy
41.67%. Performance improves across the latter two folds, but the wide
41.67%–65.00% directional range demonstrates regime sensitivity rather than
uniform stability.

For the previously observed 335-origin historical assessment segment
(15 March 2018–17 July 2019), the corrected result is:

| Method | MAE | RMSE | Directional |
|---|---:|---:|---:|
| Corrected ensemble | **0.101985** | **0.135043** | **66.57%** |
| Zero return / persistence equivalent | 0.120452 | 0.168745 | 53.13% |
| Historical mean return | 0.120867 | 0.169109 | 45.67% |
| Five-session momentum return | 0.161768 | 0.211786 | 63.58% |

The corrected ensemble's retrospective MAE is 15.33% below the strongest
applicable baseline, zero return. This approximately reproduces the earlier
exploratory 0.1019 versus 0.12045 observation, but it was not tuned toward that
number and is not fresh promotion evidence.

## Probabilistic result

Finite-sample-corrected split conformal residuals produce a nominal 80% symmetric
P10–P90 interval. On the reused 335-origin historical assessment segment,
measured coverage is 88.96% and mean width is 0.408325 log-return units. This is
a retrospective marginal coverage measurement, not a claim that conditional
intervals are calibrated to 80%. Market non-stationarity can violate conformal
exchangeability; the measured overcoverage here and v6.2's 67.42% undercoverage
are direct distribution-shift warnings.

## Why this is not `ML_WINNER`

SeaCharter versions already inspected historical holdouts from the same 2012–2019
dataset, and the v6.2 architecture followed inspection of v6.1 final results.
Consequently, choosing or promoting v6.3 on another partition of this history
would perform architecture-level meta-selection against reused evidence.

The registry therefore records `PROMOTION_PENDING_FRESH_EVIDENCE`, not failure
and not `ML_WINNER`. Promotion requires provenance-approved observations never
used in development, architecture selection, hyperparameter selection, or any
previous final-test inspection. The preferred evidence is post-2019 Panamax
history from an approved source, evaluated once under the frozen H10 feature,
model, ensemble, embargo, metric and interval definitions.

## Reproduction

When the ignored incoming ZIP is locally available:

```powershell
cd services/intelligence
python -m scripts.audit_seacharter_v6_candidate
```

The governed output is
`data/reference/freight/evaluations/panamax_pi_h10_v6_3_retrospective.json`.
The generator is deterministic for the same package, Python dependencies and CPU
environment. Raw incoming files remain ignored and are not committed.
