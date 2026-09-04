# Paradip authoritative berth reference and feasibility

**Phase:** Recovery B1

**Publisher:** Paradip Port Authority (PPA)

**Quality:** `AUTHORITATIVE`
**Synthetic:** `false`

## Sources and freshness

The normalized berth snapshot comes from the official PPA
[Berth Specifications](https://paradipport.gov.in/berth-specifications/) page.
At retrieval on 4 September 2026 UTC, that page stated “Last updated on: 23
February, 2026” and its semantic table yielded 24 records.

The official [Berthing Policy](https://paradipport.gov.in/berthing-policy/)
page stated “Last updated on: 14 August, 2026” and listed “Revised Berthing
Policy for the FY 2026-27.” The policy listing and document locator are retained
as related provenance. Phase B1 does not silently convert policy text into berth
dimensions or feasibility constraints.

`source_updated_date`, `retrieved_at`, and `effective_date` have different
meanings. The first is what the page reports, the second is TideForge's UTC
acquisition time, and the third is an explicitly stated operational validity
date. Neither page states a precise operational effective date for the parsed
facts, so `effective_date` remains `null`.

## Provider and snapshot boundary

`ParadipPortAuthorityProvider` is the only live acquisition boundary. It checks
the HTTPS authority host, response media type and size, parses semantic table
columns with row/column-span support, normalizes into Pydantic models, and emits
`data/reference/ports/paradip.json`.

Application runtime uses only that last-known-valid repository artifact. The
snapshot records provider/parser versions, source and policy metadata, source
semantic-content checksums, retrieval/update dates, stable IDs, all source wording, and per-record
provenance.

## Conservative normalization

Source berth names, commodity text, handling text, and remarks are preserved.
Canonical mappings are intentionally narrow:

| Source term | Canonical term |
|---|---|
| `Coking Coal` | `COKING_COAL` |
| `Thermal Coal` | `THERMAL_COAL` |
| `IOP(Iron Ore Pillet)` | `IRON_ORE_PELLETS` |

Generic `Iron Ore`, `General Cargo(Dry Bulk Cargo)`, petroleum, fertilizer,
container, and project-cargo terms remain unsupported for commodity matching.
They produce `UNKNOWN`, never guessed compatibility. Unknown dimensions remain
`null`; they are never converted to zero or inferred from vessel class or DWT.

Handling normalization distinguishes `MECHANISED`, `NON_MECHANISED`,
`PIPELINE`, `MOBILE_CRANE`, and `UNKNOWN`, while retaining the original PPA
wording.

## Feasibility semantics

Each assessment emits commodity, LOA, beam, and draft checks with reason codes,
human-readable explanations, actuals, and limits. Source remarks that cannot be
evaluated from Phase B1 vessel inputs are surfaced as operational conditions,
not ignored.

Overall aggregation is fixed and conservative:

```text
REJECTED > UNKNOWN > CONDITIONAL > FEASIBLE
```

- `REJECTED`: at least one known hard constraint fails.
- `UNKNOWN`: no hard failure, but a decision-relevant fact or compatibility
  mapping is missing.
- `CONDITIONAL`: known checks fit, but a source-derived operational condition
  applies.
- `FEASIBLE`: all supported facts fit and no source condition is triggered.

For Berth 03, PPA states a 16.00 m admissible draft and says berthing vessels up
to 16 m draft occurs during high tide. TideForge therefore marks a vessel at the
16.00 m boundary `CONDITIONAL`, returns `HIGH_TIDE_BERTHING`, and performs no
tide prediction. A draft above 16.00 m is `REJECTED`. For Berths 05/06, the
tabulated 14.50 m draft and the remark allowing up to 16.0 m during high tide are
represented as a conditional extension rather than overwriting the tabulated
value.

## Refresh and drift safety

Run `npm run py:refresh:paradip` only as an explicit developer action. The
workflow fetches into memory, parses a candidate, validates it, writes a sibling
temporary file, reloads that file through the snapshot model, and uses an atomic
replace. Any acquisition, parse, validation, or write failure preserves the
previous snapshot.

Guards detect a missing table, missing semantic columns, zero or malformed rows,
invalid/non-positive dimensions, duplicate IDs/sequences, disappearance of
critical Berth 03, unexpected berth identifier-set changes, and source-date
regression. Harmless surrounding markup changes do not matter because selection
is semantic rather than CSS-position based.

## Operational limitation

TideForge berth feasibility is decision-support logic. It is **not** navigation
advice, pilotage authorization, berth booking authorization, or final port
clearance. Operational use requires confirmation against current port notices,
the current berthing policy, and the responsible port and maritime authorities.
