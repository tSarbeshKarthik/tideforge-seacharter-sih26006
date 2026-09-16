# Route-rate evidence and readiness — v1

## Boundary

Phase 2 adds an independent [forecasting and validation stack](route-rate-forecasting.md).
The Phase 1 fixture eligibility rules below remain unchanged. The forecast endpoint
now exists, but normal serving still returns MODEL_REQUIRED with null numerical outputs.

This additive external-planning contract describes **concluded commercial fixture
rates in USD per metric tonne**. It does not train or serve a forecasting model,
convert an index, estimate a freight rate from voyage costs, or make a charter
decision. Existing TF-RC01, H14, v6.4 and v8 governance remain separate.

**A valid fixture file does not automatically mean model ready, optimization
ready, or operationally executable.** No commercial fixture dataset or approved
route-specific USD/MT model is installed in this phase. No target data means no
USD/MT forecast. An eligible row is a data-contract result, not evidence of model
accuracy, sufficient sample size, representativeness or independent observations.

## Contracts and target definition

Python contracts: `domain/freight_fixtures.py`, `domain/route_rate.py`,
`domain/cost_scope.py`, `domain/external_planning.py` under `services/intelligence`.
TypeScript mirrors: `packages/domain/src/route-rate.ts`.
Every input uses explicit `schema_version: "1.0"`; extra fields are forbidden.

Required fixture fields:

| Group | Fields |
|---|---|
| Identity | `fixture_id`, `source_record_id`, nonnegative integer `revision_id`, `schema_version` |
| Timing | `fixture_date`, `label_available_at`, `ingested_at`, `timestamp_precision` |
| Route | `origin_location_id`, `destination_location_id`, `route_definition_version` |
| Cargo | `vessel_class`, `commodity`, positive finite `cargo_quantity_mt`, `quantity_basis` |
| Shipment | `laycan_start`, `laycan_end` |
| Commercial | `contract_type`, `rate_basis_id`, `rate_status`, `gross_or_net`, `commission_status`, `cost_scope` |
| Target | `target_measure: FIXTURE_RATE`, `target_unit: USD_PER_MT`, positive finite `freight_rate_usd_per_mt` |
| Provenance | `source_id`, `source_version`, `raw_sha256`, `provenance_quality`, `evidence_locator` |
| Rights | `rights_id`, `allowed_uses`, `rights_valid_from`, `rights_valid_to`, `redistribution_policy` |
| Classification | explicit `is_synthetic`, `quality_flags` |

`cost_scope.cost_scope_id` names the inclusion structure, with all nine cost
components and the commercial perspective explicitly recorded. No cost scope is
guessed. Wet and dry metric tonnes are different quantity bases and are never
silently pooled. Cargo and rate cannot be zero, negative, infinite, NaN or boolean.
Dates are ISO calendar dates; availability, ingestion and rights timestamps must
have timezone offsets. Reversed laycans and inconsistent chronology are rejected.
The source must document DATE versus SECOND precision; date-only availability
must have a conservative, documented timestamp before ingestion.

The only supported target rate basis is `VOYAGE_FREIGHT_USD_PER_MT_V1` for
concluded SPOT or COA observations. Other explicitly identified commercial bases
can be retained as ineligible records for diagnosis. No rate, currency, gross/net,
commission, quantity-unit or index conversion is implemented.

**Baltic, HSI, SI, PI and CI index values are never USD/MT fixture targets.**
An index forecast is a market-index research signal. Calculated voyage economic
cost is an operating-cost calculation, not a market quote or concluded fixture.
Ingestion rejects non-fixture target measures and non-USD/MT units and excludes
unsupported rate bases. It cannot prove that a source deliberately mislabelling a
number is truthful: source review and verifiable evidence are mandatory before
administrator installation. API callers cannot submit training rows or promote
their assertions into trusted fixture evidence.

## Deterministic ingestion

`ingest_fixtures(rows, source=manifest, as_of=aware_timestamp, mode=...)` validates
normalized mappings. `ingest_fixture_csv(payload, ...)` accepts UTF-8 CSV bytes:
compound cells (`cost_scope`, `allowed_uses`, `quality_flags`) contain JSON;
booleans use `true`/`false`, revisions use nonnegative integer text. Dates and
numeric cells pass through explicit schema validation; blank targets stay missing.

The immutable result contains accepted schema-valid fixtures, every rejected
record with reason codes and field locations, training-eligible fixtures,
training-ineligible fixtures and reasons, source manifest, request as-of/mode,
source checksum/basis, and counts. Accepted plus rejected equals submitted;
eligible plus ineligible equals accepted. Unsupported commercial bases are
accepted raw evidence but cannot be training targets. Invalid CSV framing,
encoding or headers is an explicit whole-batch error; no rows are silently skipped.

Two checksums have distinct roles:

- `source.raw_sha256` fingerprints the upstream evidence document. Every accepted
  row must match its source ID, version and raw digest to the supplied manifest.
- `source_checksum` fingerprints the transport batch: SHA-256 of stable, sorted,
  normalized compact JSON for mappings; SHA-256 of the exact bytes for CSV.
  This avoids embedding a file's own digest into that same file.

Source/evidence IDs and rights assertions are administrator-reviewed inputs,
not automatically verified licenses. Rejection JSON and its digest preserve the
normalized rejected record for diagnosis. They are internal ingestion outputs;
readiness APIs expose aggregate counts/checksums, not private rejected rows.

## Eligibility and revisions

Each source's complete revision history must be ingested together at one manifest
version. The readiness catalog rejects multiple batches for the same source ID,
preventing separate batches from bypassing revision resolution. Fixture identity
is source-scoped; revision ordering uses integers, not arrival order.

- Latest revision **available at `as_of`** is authoritative. Future labels cannot
  enter eligible targets. Retrospective ingestion time is not proof of historical
  availability; that requires source evidence.
- Identical duplicates retain one observation and produce explicit duplicate
  rejections. Conflicting rows at the same revision are all rejected.
- Older revisions remain visible as `SUPERSEDED_REVISION`. An invalid, rights-
  expired or conflicting newer available revision does not resurrect an older
  observation. Ambiguous revision timing fails closed.
- Rights require `TRAINING`, a nonempty rights identity, and an interval covering
  `as_of`: start inclusive, end exclusive. Missing rights never imply permission.
- `RESEARCH_ANALYSIS` additionally requires `RESEARCH`;
  `OPERATIONAL_DECISION_SUPPORT` additionally requires `OPERATIONAL_INFERENCE`.
  Expired rights, unresolved provenance/route identities, quality flags, synthetic
  targets and unresolved commercial scope prevent eligibility.
- Synthetic records and their provenance must agree. They may be retained for
  labelled tests/demo/research, but never qualify as real-market training targets
  in any mode. Test factories explicitly identify themselves as synthetic test
  inputs, even when simulating an ENTERPRISE/non-synthetic source assertion to
  exercise the eligible branch. They are not installed datasets.

No cross-source deduplication or independent-sample claim is made. Later model
evaluation must resolve shared fixtures and source overlap before splitting data.
Final chronological test data cannot guide tuning or model selection.

## Commercial comparability

`compare_rate_basis` returns typed `comparable` and `reasons`. It requires exact
agreement on supported rate basis, SPOT/COA structure, concluded status,
gross/net, commission treatment, scope ID, perspective and every cost inclusion.
Evidence-reference IDs and component ordering alone do not change economics.
UNKNOWN or missing inclusion evidence cannot pass comparability. SPOT and COA,
gross and net, indicative and concluded, USD/day and USD/MT, and materially
different cost structures are never pooled. Readiness also requires exact route
definition version and wet/dry quantity basis.

## Readiness API

`POST /v1/freight/route-rate/readiness` accepts the typed v1 request: request ID,
execution mode, `as_of`, route IDs/version, vessel class, commodity, cargo quantity
and basis, commercial basis, fixing horizon and shipment window. Unsupported
scope returns readiness reasons; malformed/missing input returns FastAPI's typed
422 validation detail (`type`, `loc`, `msg`). The Phase 2 forecast endpoint is
`POST /v1/freight/route-rate/forecast`; no production model is currently installed.

The response separates:

1. **Data:** eligible comparable count, total catalog rejected count, comparable
   ineligible count, eligible date coverage, nested route/class/commodity/basis
   support, requested quantity support, rights, comparability and blocking codes.
   Raw support flags describe installed observations, including ineligible rows;
   they do not claim available training targets. Eligibility remains as-of governed.
   Quantity support is bounded by the min/max eligible observed quantity, not a
   forecast. READY means eligible comparable evidence exists for that scope;
   `statistical_sufficiency` always remains `NOT_ASSESSED`. Missing temporal
   evidence is `null`; a single dated observation has a legitimate zero-day span.
2. **Model:** in the current installation, `ready: false`, `status: NOT_READY`, `model_id: null`,
   `forecast: null`, reason **"No approved route-specific USD/MT forecasting model
   is installed."** The additive Phase 2 readiness fields distinguish training-count
   readiness, evaluated evidence, approved models and serving readiness when future
   authentic data/models are installed. Readiness itself never returns a forecast.
3. **Operational:** `UNKNOWN / CLEARANCE_NOT_ASSESSED`, independently of data.
   Fixture availability cannot establish vessel, berth, port or terminal clearance.

The catalog is currently empty. Neither endpoint substitutes TF-RC01 inputs,
index forecasts, reference assumptions or voyage costs for custom missing data.
See [procurement request](procurement-request.md) for full external readiness.
