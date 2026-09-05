# Incoming freight research audit — 2026-09-05

Raw supplied files remain under the gitignored `data/incoming/friends/`
boundary. Derived validation records and model artifacts are checked in; raw
source copies are not.

## Incoming inventory

| File | Bytes | SHA-256 | Result |
|---|---:|---|---|
| `SeaCharterAI_v2 (2).ipynb` | 339,810 | `b19e4e3cc27afdfa5277e4e45b8a10589c7c076becbf4cf9b21a04e95f935c99` | Independently audited; no source/licence metadata |
| `CMO-Historical-Data-Monthly.xlsx` | 586,735 | `9fdcfa8a2aed9a1bb545a10c1a5ce036c6a0acd4766f450424ca800b4b5a0225` | World Bank Pink Sheet; approved supporting feature |
| `DCOILWTICO (1).csv` | 22,039 | `b5d8e699fac30649ab4aeda73d66ed9fd8a568c89f9f05e610d32fcde639f256` | No target-period overlap; excluded |
| `BDI_data (1).csv` | 68,362 | `38f43ae99bbf7e3b65af7ee5470905a5868ddd3752c143fc97087bf82a6d55f9` | Exact semantic match to the Mendeley version 1 workbook |

## Mendeley validation and attribution

Official metadata was retrieved independently from Mendeley Data and DataCite.
The dataset is **“baltic dry index freight rates47”**, version 1, contributed
by Bangar Raju Totakura, published 9 November 2020, DOI
[`10.17632/t76ckh2ygg.1`](https://doi.org/10.17632/t76ckh2ygg.1), under
CC BY 4.0.

Mendeley exposes one file, `edited BDI data1.xls` (272,896 bytes), with official
and locally verified SHA-256
`0689b716f21a10d9510bb6f1739a18c296c1efb8a8c5e4450788e480a15791d4`.
The official workbook and received CSV have the same seven columns, 1,749
dates, every numeric value, and every null position after date and display-only
numeric normalization. Result: `EXACT_SEMANTIC_MATCH`; binary comparison is not
applicable across XLS and CSV packaging.

Required attribution: Totakura, Bangar Raju (2020), “baltic dry index freight
rates47”, Mendeley Data, V1, DOI 10.17632/t76ckh2ygg.1, CC BY 4.0.

This resolves the received file’s repository origin and use basis. It does not
make the data a licensed Baltic Exchange feed, enterprise data, Ministry data,
or SAIL evidence. TideForge therefore classifies it `PUBLIC_THIRD_PARTY` and
uses it only as `RESEARCH_EVALUATION_ONLY`.

## Index semantics and missingness

The workbook schema and Baltic Exchange index taxonomy establish:

| Column | Meaning | Unit | Model use |
|---|---|---|---|
| `HSI` | Baltic Handysize Index | index points | lagged Variant B/C feature |
| `SI` | Baltic Supramax Index | index points | lagged Variant B/C feature |
| `PI` | Baltic Panamax Index | index points | target |
| `CI` | Baltic Capesize Index | index points | lagged Variant B/C feature |
| `DTI` | Baltic Dirty Tanker Index | index points | excluded |
| `CTI` | Baltic Clean Tanker Index | index points | excluded |

`PI`, `HSI`, `SI`, `CI`, and `DTI` are complete. `CTI` has 846 nulls. Those
nulls remain null: no backward fill and no blanket complete-case deletion is
performed. All 1,749 valid PI observations from 2012-08-01 through 2019-07-31
remain eligible. The Mendeley description names the four dry indices but omits
the included tanker columns; that discrepancy and missing source publication
timestamps remain recorded warnings. Cross-index inputs are lagged at least one
observation.

## Notebook audit

The nbformat 4 / Python 3 notebook has 38 code cells, four markdown cells, and
saved outputs on 36 code cells. It supplies no author, source, licence, SAIL,
or Baltic attribution. Its global `ffill()` then `dropna()` discards the 846
early PI rows with missing CTI; TideForge does not reproduce that behavior.

Other findings remain material:

- `shift(-14)` means 14 observations, not 14 calendar days.
- Its initial LightGBM section scores the same outer fold used for early
  stopping; later nested cells improve that boundary, leaving inconsistent
  result families in one notebook.
- Final test frames are created but never scored.
- No five-quantile evaluation or interval coverage exists.
- The final executed commodity merge exposes completed monthly values in the
  same month, creating point-in-time leakage.
- Warnings are suppressed and source availability/revision metadata is absent.

Notebook metrics are not TideForge evidence.

## Supporting-feature ingestion

Direct Pink Sheet label validation confirms the notebook’s positional mapping
bug: Brent is zero-based column 2, WTI 4, Australian coal 5, and South African
coal 6. The notebook instead assigned column 3 to Brent and column 6 to
Australian coal. TideForge imports by validated labels and asserts positions.

The real importer accepted 800 monthly periods (1960-01 through 2026-08),
3,200 four-series observations, and original units. Missing counts are Brent
0, WTI 264, Australian coal 120, and South African coal 288. Monthly values are
available only from the following month. Variant C uses only Brent and
Australian coal; Australian coal is not relabelled as coking coal.

The supplied daily WTI file contains 1,305 rows from 2021-09-01 through
2026-09-01 with 57 nulls. It does not overlap the target and is excluded.

## Readiness and evaluation outcome

The real authorization status is `RESEARCH_EVALUATION_ONLY`; dataset readiness
is `READY_WITH_WARNINGS` with zero critical errors. Development used expanding
walk-forward folds and a 14-observation embargo. The untouched final 56-row
holdout was consumed once, spanning prediction dates from 2019-04-23 to
2019-07-11 and target dates through 2019-07-31.

Both frozen ML formulations lost to their strongest baseline:

- level: ML MAE 357.9065 versus persistence 301.0000;
- log-return: ML MAE 0.219547 versus historical-mean-return 0.202407.

Promotion is `BASELINE_WINNER`. Quantile metrics are measured research evidence,
not a calibration or production claim. Panamax index points are never converted
to DBCT→Paradip USD/MT.
