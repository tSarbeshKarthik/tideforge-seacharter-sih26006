# Review changelog

Fixes applied during an independent code review (full retrain + forecast + test-suite
verification performed against these changes). The shipped `v7_final_artifacts/`
model files were NOT retrained or altered — these are source-code correctness fixes
only.

## Fixed

1. **`seacharter_v7_final.py` — missing `baselines()` function.**
   `nested_outer_evaluation()` called an undefined `baselines(fit_frame, predict_frame,
   target)` in four places, so `train_final()` raised `NameError` immediately on any
   retraining attempt. Added the function back (Zero / HistoricalMean / Momentum10),
   matching the baseline logic already used at inference time in `predict_named()`.
   Verified: `train_final()` now runs end-to-end and reproduces sane benchmark metrics.

2. **`seacharter_v7_final.py` + `market_context.py` — CMO header parsing crash on
   newer pandas.** Header-row detection did `raw.iloc[header_row].astype(str)` then
   checked `"Crude oil, Brent" in h` per cell. On pandas versions where `astype(str)`
   no longer coerces `NaN` cells to the literal string `"nan"` (e.g. pandas 3.0, which
   `requirements.txt` does not pin against), this raises `TypeError: argument of type
   'float' is not iterable` on the bundled `CMO-Historical-Data-Monthly.xlsx`. In
   `seacharter_v7_final.py` this broke `load_raw()` unconditionally (even with
   `use_cmo=False`, since CMO is always parsed). In `market_context.py` it was
   swallowed by a try/except and silently downgraded `status` to `"partial"`, dropping
   the CMO context without a loud failure. Fixed both by adding `.fillna("")` before
   `.astype(str)`. This also unblocks the existing test
   `test_cmo_parser_and_feature_builder_survive_column_shift`, which was already
   written to guard this exact scenario.

3. **`sea_charter_integration.py` — duplicated vessel-code mapping.** Replaced a
   hardcoded `{"CI_NCM": "CI"}` lookup with an import of the canonical
   `FORECAST_INDEX_MAP` from `seacharter_decision_engine.py`, so the two modules can't
   silently drift apart if another vessel class is added later.

4. **`seacharter_decision_engine.py` — vessel candidates didn't carry a
   human-readable name or (for idle matches) their feasibility status.**
   `optimize_vessel()`'s output only exposed the machine `vessel_class` code
   (e.g. `"HSI"`), so any UI/demo layer had to remember to separately join
   against `VESSEL_SPECS` to show `"Handysize"` instead of `"HSI"` — an easy
   thing to skip under deadline pressure, and specifically the failure mode
   that produces a demo silently saying "HSI is feasible" instead of properly
   surfacing that the candidate is CONDITIONAL. Added a `vessel_name` field to
   `optimize_vessel()`'s output (sourced from `port_feasibility()`'s existing
   `name` column) and, separately, to `match_idle_vessels()`'s output, which
   was also missing `port_status` entirely — that function filters on
   `status in {FEASIBLE, CONDITIONAL}` but never returned which one a given
   match actually was, so a caller had no way to distinguish a verified match
   from a conditional one. Both are additive fields; no existing output was
   removed or renamed, and the fix required care around a real pandas
   footgun: `row.name` on a DataFrame row returned by `iterrows()` is a
   reserved pandas attribute holding the row's *index*, not the value of a
   column literally called `"name"` — the fix uses `row["name"]` throughout to
   avoid silently harvesting row indices instead of vessel names.

## Not changed

- Model architecture, feature set, hyperparameters, and economics defaults are
  untouched.
- The shipped `.joblib` artifact and `retrospective_benchmark_metrics.csv` are the
  original files — they were not regenerated.
- Nothing about the historical-BDI/limited-dataset scope was treated as a defect;
  those limitations are already explicitly and correctly documented in
  `FREEZE_STATUS.md`.
