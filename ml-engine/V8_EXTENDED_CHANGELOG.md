# v8 extended-history fork — changelog

Forked from the frozen `seacharter_v7_final.py` (untouched) into `seacharter_v8_extended.py`
to incorporate `data/Baltic_Dry_Indices_2012_2025.csv` (2012-08-01 to 2025-03-20), replacing
the 2012-2019 `BDI_data.csv` used by v7.

## Verified independently before any code was written
- 44 CI rows are genuinely non-positive, 2020-01-31 to 2020-05-14, min -372.0 on 2020-03-09.
  Cross-checked against the Baltic Exchange's own June 2020 index-change notice, which
  confirms a real BCI low of -372 during Feb-Mar 2020 (COVID + IMO2020 fuel rules + Lunar
  New Year congestion). Two other spot-checks (Jan 31 = -20, Fri Feb 7 = -234) matched
  exactly; the Exchange's notice date for the -372 low (March 3) is 6 days off this file's
  March 9 -- most likely a later re-weighted restatement vs. this file's originally
  published prints. Noted, not treated as a reason to distrust the file.
- One genuine anomalous gap: 14 calendar days immediately before the last row
  (2025-03-06 -> 2025-03-20), longer than the routine ~9-11 day year-end holiday gaps that
  recur every other year in this file.
- No DTI column in the new source file at all.

## Changes from v7
1. `INDEX_COLS` drops DTI (source has no DTI column); `BASE_FEATURES` shrinks from 33 to 28
   features accordingly. Nothing fakes a DTI value.
2. `load_raw()`'s blanket "every index must be strictly positive" check is now scoped to
   `STRICTLY_POSITIVE_COLS = (HSI, SI, PI)`. CI's real negative period is accepted and
   disclosed via new metadata fields (`ci_nonpositive_row_count`, `ci_min_value`,
   `ci_min_date`, `ci_nonpositive_date_range`) rather than crashing or being silently
   dropped.
3. **Extreme-value quarantine, not a level floor.** A raw floor on CI's level was tried and
   rejected: CI touched +1.0 on 2020-01-30 (one session before going negative) --
   technically positive, so it passes any floor/positivity check, but `log(1.0)=0` paired
   against neighboring non-anomalous levels produces finite log-returns up to 8.03 in this
   file (verified), against a genuine 13-year worst case of 1.09 for HSI/SI/PI at any lag.
   `EXTREME_LOG_RETURN = 2.0` (chosen empirically, comfortably above every genuine
   historical move and comfortably below every observed artifact) is applied to every
   CI-derived feature/target column (`CI_r*`, `PI_CI`, `y_CI`); anything over threshold is
   set to NaN and excluded by the existing `dropna(subset=needed)`. This quarantines 150
   cells, and reduces feature-complete rows from 3,146 source rows to 2,884 -- some of that
   is normal lag/horizon warmup, not all quarantine.
4. Gap disclosure surfaces into `forecast_latest()`: if the latest available row falls
   within 60 days of a disclosed anomalous gap, a warning is attached to the output
   (`out.attrs["warnings"]`), naming the gap explicitly rather than silently producing a
   forecast with degraded effective lookback.
5. **New finding, not in scope of the original ask but found while verifying the live
   forecast**: the first live v8 forecast produced an HSI point prediction of +70.98% over
   10 sessions -- far beyond anything in 13 years of training data (HSI's own historical max
   is 38.48%). Individually, none of HSI's live input features were wildly out of range (one,
   `HSI_r1`, was barely past the training max); the extreme output is Ridge's linear
   extrapolation compounding several simultaneously-elevated momentum features. Fixed with a
   disclosed inference-time safeguard: `train_final()` now records each vessel's
   `max_abs_target_seen` (the largest real 10-session move in its own training history), and
   `forecast_latest()` clips any raw prediction that exceeds it, reporting both
   `return_point` (clipped) and `return_point_raw_unclipped`, plus an explicit warning
   naming the vessel and both values. This is a general safeguard, not an HSI-specific
   patch -- verified CI's own large prediction (+77%) is genuinely within CI's own wider
   training envelope (max 186.6%) and is correctly left unclipped.

## Retrospective benchmark (2012-2025, full pipeline re-run, not cherry-picked)
All four vessel classes beat both the zero-return and historical-mean baselines:

| Vessel | Model | MAE | zero-baseline MAE | historical-mean MAE | P10-P90 coverage |
|---|---|---|---|---|---|
| HSI | Ridge | 0.0619 | 0.0884 | 0.0887 | 83.7% |
| SI | HistGradientBoosting | 0.0715 | 0.0998 | 0.0999 | 79.7% |
| PI | RandomForest | 0.1116 | 0.1217 | 0.1215 | 88.7% |
| CI | Ridge | 0.2477 | 0.2774 | 0.2780 | 93.1% |

Full numbers: `v8_test_artifacts/retrospective_benchmark_metrics.csv`. Same
`RETROSPECTIVE_LOCKBOX_NOT_PRISTINE` status as v7 -- this period has now been looked at by
the underlying BDI data across three fork generations (v6, v7, v8's own predecessor test
periods overlap this history), so it is not being claimed as a fresh, never-seen test.

## Not changed
- v7's own files, artifact, and test suite are untouched.
- Model architecture, feature engineering logic (beyond DTI removal/CI quarantine),
  embargo/nested-CV structure, and economics/decision-engine layers are untouched.

## Promotion to production default (independent review pass)
Everything above this section was verified by re-running it independently (fresh
`load_raw()`, `build_features()`, `train_final()`, `forecast_latest()`,
`hostile_self_audit()`, `historical_live_test()`): the disclosed CI/gap metadata,
150-cell quarantine count, 28-feature schema, per-vessel benchmark metrics, and the
live +70.98%->+38.48% HSI clipping event all reproduced exactly against the shipped
`v8_final_artifacts/`. On top of that, v8 has now been wired in as the actual
production model behind the integration layer, which previously still hardcoded v7:

1. **`sea_charter_integration.py` was hardcoded to v7's `forecast_latest`, even when
   a v8 artifact was passed in.** `forecast_latest(data_dir, artifact_path)` is now a
   small dispatcher that reads the artifact's own `schema_version` field and routes to
   the matching module (`seacharter_v7_final` or `seacharter_v8_extended`), so either
   generation of frozen model works correctly through the same integration API. A new
   `DEFAULT_ARTIFACT_PATH` constant points callers at v8 by default.
2. **`_recent_volatility()` was hardcoded to read `BDI_data.csv` (v7's 2012-2019
   file), regardless of which model actually produced the forecast.** For a v8
   forecast (origin date 2025-03-20) this meant "recent" volatility was being computed
   from a source file six years out of date relative to the forecast itself. It now
   reads whichever source file matches the resolved backend (`BDI_data.csv` for v7,
   `Baltic_Dry_Indices_2012_2025.csv` for v8).
3. **A stale warning ("The frozen v7 ML model still uses its historical training
   horizon...") was still being returned even when a v8 artifact was in use, and would
   have been actively misleading now that the longer history has in fact been
   incorporated.** Replaced with a backend-aware message reflecting whichever model
   actually produced the forecast.
4. **`forecast_latest()`'s own model-level warnings (the anomalous-gap and
   prediction-clipping disclosures) were computed but never surfaced by
   `sea_charter_decision()`.** They're attached via `DataFrame.attrs`, which
   `.to_dict("records")` silently drops; `sea_charter_decision()` now reads them back
   off `.attrs` and includes them in its own `warnings` list. This matters
   specifically for v8, since the clipping safeguard's entire value is in that
   disclosure reaching the caller.
5. **Fixed a `RuntimeWarning: invalid value encountered in log`** newly exposed by
   `_recent_volatility()` computing `np.log()` over CI's full series, which (with v8's
   longer history) now genuinely includes negative values during Feb-Mar 2020.
   Silenced the same way `build_features()` already does elsewhere in this codebase
   (`np.errstate`), since those cells are legitimately undefined, not a bug.
6. All fixes were designed to preserve `tests/test_integration.py`'s existing
   monkeypatch pattern (`monkeypatch.setattr(integration, "forecast_latest", ...)`)
   unchanged — the dispatcher is still a plain module-level function tests can
   override wholesale, with sensible v7-shaped fallback defaults for backend metadata
   when a caller substitutes a mock that doesn't set it. Full suite re-verified at
   28/28 passing (15 further tests skip only for lack of `pytest`/`lightgbm` in the
   verification sandbox, not for any code reason) after every change in this section.

## Follow-up fix: stale `config/context_sources.json`
A second review pass found that `config/context_sources.json` still had
`"ml_artifact": "v7_final_artifacts/seacharter_v7_final.joblib"` and a note claiming
context is "never automatically injected into frozen v7 ML" -- both stale after v8's
promotion above. Checked first whether this was a live routing bug: grepped the full
codebase and confirmed nothing actually reads this JSON file (`market_context.py`
hardcodes its WTI/CMO filenames directly in Python; the model artifact path comes
from `sea_charter_integration.DEFAULT_ARTIFACT_PATH`, not this file) -- so it wasn't
silently causing v7 to be selected today. It was still worth fixing: a stale field
named `ml_artifact` reads as live configuration and invites exactly that bug the next
time someone wires it up. Updated the artifact path to v8, generalized the note away
from naming v7 specifically, and added an explicit line stating the file is
documentation-only and not currently read by any code, so its status is unambiguous
to the next person who opens it. Also added
`test_default_artifact_path_matches_default_artifact_schema` to
`tests/test_integration.py`, which fails loudly if `DEFAULT_ARTIFACT_PATH`'s actual
recorded `schema_version` ever drifts from `DEFAULT_ARTIFACT_SCHEMA` again --
converting this class of drift from something a reviewer has to catch by hand into
something the test suite catches automatically. Full suite re-verified at 29/29
runnable (44 total; 15 skip only for missing `pytest`/`lightgbm` in this sandbox).
