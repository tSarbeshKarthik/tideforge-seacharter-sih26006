# Panamax v6.4 frozen external-validation plan

## Status and non-serving boundary

`PANAMAX_PI_H10_V6_4_FROZEN` is `FROZEN_PENDING_EXTERNAL_VALIDATION`.
The artifact is `RESEARCH_EVALUATION_ONLY`. Fresh evidence consumed: **false**.
The fresh-evidence gate has **not** been activated. No post-2019 market values
were fitted, scored, correlated, used for weighting, or used for feature choice.

The existing H14 `BASELINE_WINNER`, v6.3 experimental registry entry, forecast
API, decision engine, Mission Control, War Room, TF-RC01, India Impact, judge
facts and demo runbook are unchanged. This is a separate offline frozen
manifest, not a serving-registry promotion. No index-to-route-rate conversion
or SAIL/enterprise/production-performance claim is permitted.

v6.4 exists because the external combined CSV supplies HSI/SI/PI/CI but not
DTI. DTI was removed solely for schema compatibility, **not fresh performance**.
CTI, CMO and WTI are also absent. The original model family and hyperparameters
are reused unchanged from v6.3, regardless of development results.

## Quarantine inventory

All three supplied files remain ignored under `data/incoming/fresh_validation/`.
Their status is `QUARANTINED_FRESH_EVIDENCE`; rights are
`USAGE_RIGHTS_UNRESOLVED`. Only file identity, headers and dates were inspected.
Complete metadata and SHA-256 values are in
`data/reference/freight/panamax_fresh_quarantine.json`.

| File | Date rows | Encoded date coverage | SHA-256 |
| --- | ---: | --- | --- |
| `Baltic_Dry_Indices_2012_2025_FIXED.csv` | 3,146 | 2012-08-01 to 2025-03-20 | `47fcc662edd1040f8a83a1d986d56646f8c86ff4b5f3465b6c0ee24f6ca76419` |
| `Baltic Historical Data (1).xlsx` | Five sheets; see manifest | Mixed encodings; not validated chronology | `d506a7c81387a97ff2390c674cf7395ba47d5074f69fbe0008eea63237cbe248` |
| `Baltic Panamax Historical Data (1).csv` | 3,168 | 2012-07-04 to 2025-03-31 | `bc2c32e1da3041459b11f701c5a8f6993113b556cdc9355b8cc228cb05f0d05e` |

Combined CSV columns: `Date, HSI, SI, PI, CI`.
Standalone CSV and workbook columns: `Date, Price, Open, High, Low, Vol., Change %`.
Names do not establish the units or methodology of the underlying series.

The workbook mixes MM/DD/YYYY text and native Excel date cells. Its four
vessel-index sheets encode extrema 2012-01-08 to 2025-12-02, while the Dry Index
sheet encodes 1985-01-02 to 2004-12-11. These are literal decoded extrema,
**not certified coverage**. The apparent day/month inconsistency must be
reconciled against documented source exports before future scoring; no date
repair or price-based cross-source reconciliation was attempted in this phase.

The user describes these files as Investing.com-derived. Downloadability does
not establish a licence. Origin, redistribution/evaluation permissions, index
semantics, session calendar and publication availability remain unresolved.
Raw contents must not be committed or redistributed. No official SIH or
production evidence may be claimed from them while rights remain unresolved.

## Frozen architecture

Target: `log(PI[t+10] / PI[t])`, dimensionless log return, exactly ten published
sessions, not ten calendar days. Seed: 42 for the stochastic estimators.
Ridge is deterministic under its unchanged automatic solver and has no active
random sampling. Numerical libraries are limited to one thread for freezing;
RF and Extra Trees also retain `n_jobs=1`.

| Component | Unchanged v6.3 specification |
| --- | --- |
| Ridge | StandardScaler fitted on training only; alpha 10 |
| Random Forest | 300 trees; minimum leaf 5; max features 0.8; seed 42 |
| Extra Trees | 300 trees; minimum leaf 4; max features 0.8; seed 42 |
| HistGradientBoosting | learning rate 0.04; max leaf nodes 12; L2 2; seed 42; 100 iterations |
| Ensemble | Inverse inner-validation MAE weights, epsilon 1e-6; normalize to sum one |

All effective estimator/scaler parameters, including defaults, are persisted
in the manifest. No depth/estimator-count search or model combination search
was performed. HGB's unchanged `early_stopping=auto` is inactive at this
historical sample count (below 10,000); no random validation split is used.

## Exact feature contract

The ordered 28 features are:

```text
HSI_r1, HSI_r5, HSI_r10, HSI_r20, HSI_r60,
SI_r1, SI_r5, SI_r10, SI_r20, SI_r60,
PI_r1, PI_r5, PI_r10, PI_r20, PI_r60,
CI_r1, CI_r5, CI_r10, CI_r20, CI_r60,
PI_vol10, PI_vol20, PI_vol60,
PI_HSI, PI_SI, PI_CI, sin_doy, cos_doy
```

Schema SHA-256:
`31bba38543c3e8080d7dbba5ca2d2de31604a37aed81a26720aefac3fba2e0b5`.
It hashes the ordered JSON list using compact separators and UTF-8.

`X_rN = log(X[t]) - log(X[t-N])`. PI volatility is sample standard deviation
(`ddof=1`) of trailing daily log returns over 10/20/60 sessions, including t.
Cross-index features are `log(PI[t]) - log(X[t])`. Calendar features use
`2*pi*day_of_year/365.25`. No raw index levels enter the estimator.

Only indices published by the forecast origin may be used. These are
end-of-session research features, not intraday-known observations. Source
revision vintages and exact release timestamps are unavailable; the as-of
assumption must remain explicit. No forward fill of unavailable indices,
missing-as-zero substitution, future interpolation or macro join is allowed.
The offline inference function needs at least 61 complete aligned sessions
and does not require DTI/CTI even as input columns.

## Approved old training and development evidence

Source: Totakura, Bangar Raju (2020), *baltic dry index freight rates47*,
Mendeley Data V1, [DOI 10.17632/t76ckh2ygg.1](https://doi.org/10.17632/t76ckh2ygg.1),
repository-provenance-approved CC BY 4.0 research data.
Training bytes SHA-256:
`38f43ae99bbf7e3b65af7ee5470905a5868ddd3752c143fc97087bf82a6d55f9`.

Training requires this exact checksum and rejects any observation after
**2019-07-31 before feature construction**. There are 1,749 source sessions,
1,679 complete ten-session targets, last training origin 2019-07-17 and last
training target 2019-07-31. DTI/CTI may exist in the approved original CSV but
are discarded before feature construction. Final models fit all 1,679 old
targets; nothing later enters fitting, weighting or calibration.

**DEVELOPMENT_EVIDENCE_ONLY**: four expanding chronological outer folds of
60 origins, each with a separate trailing 40-origin inner validation. Both
inner and outer boundaries embargo ten sessions. Last training target precedes
first validation origin. Weights for each outer fold come only from its inner
validation. Final frozen weights are the normalized mean of these four sets
of inner weights. No final fresh holdout was consumed.

| Old development origin window | ML MAE | ML RMSE | Directional accuracy |
| --- | ---: | ---: | ---: |
| 2018-06-20 to 2018-09-12 | 0.062835 | 0.077371 | 75.00% |
| 2018-09-27 to 2018-12-19 | 0.064370 | 0.076868 | 65.00% |
| 2019-01-11 to 2019-04-04 | 0.141928 | 0.192103 | 85.00% |
| 2019-04-23 to 2019-07-17 | 0.150331 | 0.177095 | 61.67% |

Pooled **old development** observations: 240. These are not independent
non-overlapping ten-session outcomes. No confidence/significance claim is made.

| Old development method | MAE | RMSE | Directional accuracy |
| --- | ---: | ---: | ---: |
| Frozen-family ensemble | 0.104866 | 0.141563 | 71.67% |
| Zero return / persistence | 0.126842 | 0.180841 | 60.42% |
| Expanding historical mean return | 0.127041 | 0.181077 | 50.00% |
| Five-session momentum return | 0.176346 | 0.227331 | 62.92% |

Strongest old baseline: zero return. ML minus strongest baseline MAE:
**-0.0219761184** log-return units. Directional accuracy compares `prediction>=0`
with `actual>=0`; a zero-return prediction therefore counts as nonnegative.
This is directional classification agreement, not regression "accuracy".
The reused 2012-2019 history cannot justify promotion, regardless of these
results. No architecture change followed this sanity check.

## Frozen artifacts and reproducibility

- Metadata: `data/reference/freight/panamax_pi_h10_v64_frozen.json`.
- Locally trained model: `data/reference/freight/models/panamax_pi_h10_v64_frozen.pkl`.
- Model SHA-256: `de6d7bd84af8107c57c8c878e63509cc916f810edf715c5a7bc7fdfc6e48430a`.
- Runtime serving, decision-engine consumption and fresh-evidence-consumed flags: false.
- Calibration: none. No quantile, interval or coverage claims are produced.

Dependencies recorded at freeze: Python 3.12.10, NumPy 2.5.2, SciPy 1.18.1,
scikit-learn 1.9.0, joblib 1.6.0, threadpoolctl 3.6.0, openpyxl 3.1.5.
The manifest pins base commit `0e71dd72a486238807170f091ed488acf25113de` and
SHA-256 hashes of the actual training/feature source files (CRLF normalized
to LF). The enclosing freeze commit is resolvable with the recorded `git log`
command; a commit cannot embed its own hash without self-reference.

The artifact contains our fitted estimators from the approved CC BY 4.0
historical data, not supplied serialized models or fresh source contents.
Verify its hash before loading this trusted local pickle; never load an
untrusted supplier pickle. The freeze script refuses to overwrite an existing
manifest. Reproduction must use a separate controlled checkout and the pinned
old input/dependency versions, never refit the registered candidate in place.

## Predeclared future evaluation and promotion rule

The gate is implemented as a **reservation before any future scoring**, not
as a fresh evaluator run in this phase. The future evaluator must verify the
manifest-pinned model bytes and plan hash, resolve source rights, semantics,
dates and as-of availability, and obtain explicit phase authorization.

`claim_future_evaluation` atomically creates the fixed durable receipt
`data/incoming/fresh_validation/PANAMAX_PI_H10_V6_4_FROZEN.consumed.json`.
It fails closed on unresolved clearance or mismatched artifact/plan hashes.
Exclusive file creation permits only one reservation across process restarts.
The receipt is marked consumed **before** scores are computed; failure does
not reset it. Both regimes belong to the same one-use evaluation, not separate
opportunities to retest. Preserve this receipt across moves/checkouts; it is
a local governance lock, not a tamper-proof distributed service. Never remove
or relocate it to rerun a test. No real receipt exists at this checkpoint.

Primary metric: **MAE of ten-published-session PI log-return forecast**.
Secondary: RMSE and directional accuracy under the definition above.
Predeclared baselines, on exactly the same eligible origins and targets:

1. Zero return (equivalent to unchanged-index persistence).
2. Expanding mean of daily log returns available through origin, multiplied by ten.
3. Mean of the latest five daily log returns through origin, multiplied by ten.

All three must be reported. The strongest applicable baseline is the one with
the lowest MAE on that segment; baseline formulas cannot change after scoring.
Do not remove a difficult period or baseline to favor ML. Resolve eligibility
and missing-data handling without inspecting model errors before gate entry.

The frozen candidate may become `ML_WINNER` only with **strictly lower MAE
than the strongest applicable baseline** on the primary genuinely fresh
segment, with provenance/rights cleared for the stated use. There is no
invented improvement-percentage threshold. A tie is not a win. This research
decision never automatically changes serving or confers production rights.
Missing primary evidence means `INSUFFICIENT_EVIDENCE`, not substitution of a
more favorable robustness result. No fitting, reweighting, recalibration,
feature selection or retuning is allowed after either segment is revealed.

## Panamax methodology break and segment handling

The Baltic Exchange's [Circular 47/19, dated 13 December 2019](https://www.balticexchange.com/en/data-services/Circulars/market-announcements-/category-a/2019/circular-47-19---panamax-reminder.html)
states that the benchmark changed on 1 January 2020 to an 82,500-dwt vessel
and five time-charter routes. This requires a structural-break warning;
it does not establish which series or adjustment the supplied files contain.

Future evaluation must report separately, using all eligible observations:

- **Primary same/transition-regime fresh segment:** origin after 2019-07-31,
  with target date strictly before 2020-01-01, only if source semantics support
  meaningful comparability with the old dataset.
- **Post-2020 robustness segment:** origin on or after 2020-01-01. Report its
  baseline comparison independently, never as proof of a homogeneous series.
- Origins before 2020 whose ten-session targets cross the boundary are
  boundary-crossing cases, reported separately and excluded from either
  homogeneous-segment claim.

Never silently pool the segments. Pre-cutoff history, if provenance-compatible,
may supply past-only warmup features; pre-cutoff outcomes are not fresh test
observations. The trained model and weights remain identical in all segments.
This phase does not run any of these evaluations.

## Freeze verification

Baseline `npm run verify`: 436 Python + 10 frontend = **446 passing tests**.
This phase adds 33 Python contract/governance tests. Final `npm run verify`:
469 Python + 10 frontend = **479 passing tests**. ESLint, TypeScript, Next.js
production build, Ruff and mypy (55 source files) all pass. `npm run audit`
reports zero vulnerabilities; `python -m pip check` reports no broken
requirements. No hosted CI workflow is configured; these are local full-suite
results, not a claim of a remote CI run. The real evaluation receipt remains
absent and no raw incoming files are tracked.
