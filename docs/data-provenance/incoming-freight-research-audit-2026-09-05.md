# Incoming freight research audit — 2026-09-05

This audit records the supplied files without promoting unsupported source or
model claims. Raw files remain under the gitignored `data/incoming/friends/`
boundary and are not committed.

## Immutable inventory

| Incoming file | Bytes | SHA-256 | Provenance status |
|---|---:|---|---|
| `SeaCharterAI_v2 (2).ipynb` | 339,810 | `b19e4e3cc27afdfa5277e4e45b8a10589c7c076becbf4cf9b21a04e95f935c99` | Unknown author, origin, and licence |
| `CMO-Historical-Data-Monthly.xlsx` | 586,735 | `9fdcfa8a2aed9a1bb545a10c1a5ce036c6a0acd4766f450424ca800b4b5a0225` | World Bank Pink Sheet; public third-party data; CC BY 4.0 dataset terms |
| `DCOILWTICO (1).csv` | 22,039 | `b5d8e699fac30649ab4aeda73d66ed9fd8a568c89f9f05e610d32fcde639f256` | Exact received-file origin and licence unresolved |
| `BDI_data (1).csv` | 68,362 | `38f43ae99bbf7e3b65af7ee5470905a5868ddd3752c143fc97087bf82a6d55f9` | Target source, publisher, and rights unresolved |

The WTI column identifier is consistent with the FRED `DCOILWTICO` series,
whose official metadata identifies the U.S. Energy Information Administration
as source, but a column identifier does not prove that this supplied file came
from FRED. It therefore remains `UNKNOWN` provenance pending a source manifest.

## Notebook audit

The notebook is nbformat 4, Python 3, with 38 code cells, 4 markdown cells,
and saved outputs on 36 code cells. It contains no author, source, licence,
SAIL, or Baltic attribution. Its filename reference `BDI_data.csv` also differs
from the received `BDI_data (1).csv`.

The useful methodological intent is chronological ordering, a final 20%
holdout declaration, expanding validation folds, a 14-observation embargo,
zero-return/momentum/historical-mean baselines, and later nested early-stopping
logic. These saved notebook results are not TideForge evaluation evidence for
the following reasons:

- The received target has 1,749 rows, but `CTI` is blank in 846 early rows.
  Global `ffill()` followed by `dropna()` silently reduces the notebook input
  to the 903 complete rows from 2015-12-16 through 2019-07-31.
- The claimed “14-day” horizon is `shift(-14)`: 14 observations, not 14
  calendar days.
- The initial LightGBM section uses each outer validation fold for early
  stopping and scoring. Later nested sections repair that selection boundary,
  but the notebook preserves both result sets.
- The final test frames are created but never passed to a prediction or metric
  call. No untouched final test was consumed.
- No p10/p25/p50/p75/p90 forecasts, pinball loss, or interval coverage are
  implemented.
- Execution counts are out of document order. In particular, physically final
  commodity-alignment cell 40 performs a same-month backward merge, making a
  completed monthly average available during that same month. A prior cell
  uses next-month availability correctly, so a clean top-to-bottom run ends in
  the leaking state.
- Warnings are globally suppressed and no source provenance, rights, revision
  policy, or point-in-time release timestamp is attached to the target.

## Direct Pink Sheet validation and import

The supplied workbook contains `Monthly Prices` with the exact title “World
Bank Commodity Price Data (The Pink Sheet)” and update date 2026-09-02. Direct
label inspection proves the notebook mapping bug:

| Zero-based column | Workbook label | Correct TideForge series |
|---:|---|---|
| 2 | Crude oil, Brent | `WB_BRENT` |
| 3 | Crude oil, Dubai | Not selected |
| 4 | Crude oil, WTI | `WB_WTI` |
| 5 | Coal, Australian | `WB_COAL_AUSTRALIAN` |
| 6 | Coal, South African ** | `WB_COAL_SOUTH_AFRICAN` |

The notebook instead renames column 3 to Brent and column 6 to Australian coal.
The real TideForge importer now resolves semantic labels, accepts the source's
trailing footnote asterisks, and preserves its replacement-character missing
marker as null.

Import result: 800 monthly periods from 1960-01-01 through 2026-08-01; 3,200
four-series observations. Units are `($/bbl)` for Brent and WTI and `($/mt)`
for both coal series. Missing counts are Brent 0, WTI 264, Australian coal 120,
and South African coal 288. Values are conservatively model-available from the
first day of the following month. The 2012-08-01 through 2019-07-31 target
window is within coverage.

## WTI import

The strict importer accepted exactly `observation_date,DCOILWTICO`: 1,305 daily
rows from 2021-09-01 through 2026-09-01, in USD per barrel, with 57 missing
values preserved as null and no forward-fill. In the absence of timestamps,
availability is conservatively next day. The series has no temporal overlap
with the target candidate, which ends 2019-07-31, and remains blocked because
the received file's provenance and licence are unresolved.

## Target readiness and decision

The supplied target schema is exactly `Date, HSI, SI, PI, CI, DTI, CTI`.
Rows are reverse chronological, dates are unique, and coverage is 2012-08-01
through 2019-07-31 (1,749 rows; maximum observed gap 11 days). `HSI`, `SI`,
`PI`, `CI`, and `DTI` are complete and positive. `CTI` is missing in 846 rows;
all fields are complete in 903 rows. Index units are points, but the provider's
definitions, publication timing, and revision policy are not supplied.

The existing governance authorization gate returns `BLOCKED` for:

- `ORIGINAL_SOURCE_REFERENCE_MISSING`
- `TARGET_PROVENANCE_NOT_APPROVED`
- `TARGET_USE_RIGHTS_UNRESOLVED`
- `SUPPLIER_AND_REDISTRIBUTION_FACTS_MISSING`

The dataset-readiness gate returns `NOT_READY` because provenance and licence
are unknown. Consequently the authoritative forecasting status is
`TARGET_DATA_BLOCKED`. No training, final-test consumption, probabilistic
forecast, evaluation artifact, or trained artifact was produced. Panamax index
points were not converted to DBCT-to-Paradip USD/MT.
