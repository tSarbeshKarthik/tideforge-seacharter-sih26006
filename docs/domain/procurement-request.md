# External operator procurement request — v1

## Purpose and scope

`POST /v1/procurement/readiness` assesses a user-specified planning request.
It does not construct optimizer candidates, forecast USD/MT, recommend a charter,
or silently replace the request with TF-RC01. The frozen reference/demo path
continues to return FIX / 100% / SPOT / TF-RC01-SPOT-FIX-100 through its existing
explicit flow. External contracts are additive and versioned.

Contracts: `services/intelligence/domain/procurement.py`; TypeScript mirror:
`packages/domain/src/procurement.ts`, exported from the domain package index.

## Required operator scope

| Field | Meaning |
|---|---|
| `schema_version`, `request_id` | Explicit `1.0` and caller request identity |
| `mode`, `as_of` | Explicit execution mode and timezone-aware knowledge boundary |
| `commodity`, `total_cargo_quantity_mt`, `quantity_basis` | Commodity enum, positive finite total cargo, wet/dry metric tonnes |
| `origin_location_id`, `destination_location_id`, `route_definition_version` | Explicit route identity and version, with no inferred endpoints |
| `shipment_window_start/end` | Inclusive calendar shipment/delivery planning window |
| `contract_horizon_start/end` | Inclusive contract coverage containing the shipment window, starting on/after `as_of` |
| `permitted_vessel_classes` | Nonempty unique subset of HANDYSIZE, SUPRAMAX, PANAMAX, CAPESIZE |
| `preferred_vessel_classes` | Explicit possibly empty unique subset of permitted classes |
| `risk_preference` | Existing COST_FOCUSED / BALANCED / SUPPLY_SECURITY vocabulary |
| `commercial_basis` | Contract/rate terms plus `cost_scope` and commercial perspective |
| `operator_evidence` | Field-level provenance assertions; empty list causes an input-readiness block |

Optional constraints remain `null` when absent: `number_of_voyages` (positive
integer min/max), `minimum_parcel_mt`, `maximum_parcel_mt`, `inventory_requirements`
(current/minimum stock, daily consumption, measured-at timestamp) and
`delivery_requirements` (nonempty dated incremental quantity obligations).
Delivery quantities cannot exceed total cargo or fall outside the shipment window.
Inventory measurements cannot be from after `as_of`. Low stock is representable;
inventory adequacy is not assessed in this phase. Reversed/impossible parcel and
voyage bounds are rejected. Missing values are never fake zeros.

Evidence records specify `field_name`, `source_reference`, `available_at`,
`provenance_quality` and `is_assumption`. Duplicate/unknown field names are invalid.
Every supplied planning field (including non-null optional constraints) requires
an as-of available, known-provenance evidence record for operator readiness.
Envelope metadata does not require separate evidence. These are source assertions,
not verification that a charterparty or port authority has approved the request.

Structurally invalid requests return typed 422 field/model validation details;
valid but insufficient requests return named readiness statuses and reason codes,
such as `OPERATOR_EVIDENCE_REQUIRED`, with missing fields named in `detail`.

## No inferred parcels or fixing dates

A multi-voyage total is not a vessel load. This phase assesses fixture quantity
support only when equal min/max parcel constraints supply an exact parcel, or
the operator specifies exactly one voyage (then the explicit total is its parcel).
Otherwise route-data readiness returns `OPERATOR_INPUT_REQUIRED /
PARCEL_QUANTITY_REQUIRED` and no per-class assessment. This does not reject a
structurally valid broad planning request; allocation remains later-phase work.

Each permitted class receives an independent assessment; one supported class
does not make all classes supported. The reported fixing-readiness interval runs
from contract start to shipment start; it is an explicit assessment envelope,
not an optimized fixing date or forecast. Shipment and contract windows remain
visible in the echoed request.

## Independent readiness gates

| Gate | This phase |
|---|---|
| Operator validity | READY only for structurally valid, evidenced, mode-compatible fields; otherwise OPERATOR_INPUT_REQUIRED |
| Route-rate data | Per-class eligible/comparable evidence assessment, or explicit input/data requirement |
| Route-rate model | NOT_READY / false, null model and forecast, exact missing-model reason |
| Origin operational evidence | PARTIAL if existing reference files are present; UNKNOWN if missing/unresolved; never clearance |
| Destination operational evidence | Same independent evidence-presence check |
| Vessel-class evidence | UNKNOWN; vessel class is not draft, dimensions, gear or acceptance |
| Voyage-economic inputs | OPERATOR_INPUT_REQUIRED; inclusion metadata supplies no sourced dollar amounts |
| Contract inputs | At most PARTIAL; executable quotes, COA schedules and terms still required |
| Optimization | BLOCKED / OPTIMIZATION_NOT_IMPLEMENTED for the generalized external path |
| Execution | BLOCKED / EXECUTION_BLOCKED; `recommendation: null` in every mode |

Statuses distinguish READY, PARTIAL, BLOCKED, UNKNOWN, DATA_REQUIRED,
MODEL_REQUIRED and OPERATOR_INPUT_REQUIRED. The route model uses the more
specific fixed `NOT_READY` response. UNKNOWN clearance cannot become an execution
recommendation even with eligible data and valid operator input.

## Execution modes

- **REFERENCE_DEMO:** labelled synthetic/reference assumptions are representable.
  This new endpoint still returns readiness only; it does not invoke TF-RC01.
- **RESEARCH_ANALYSIS:** governed research/private/archived evidence may be used
  with compatible unexpired rights. Outputs are not enterprise performance.
- **OPERATIONAL_DECISION_SUPPORT:** synthetic training targets and expired or
  incompatible rights are prohibited. Synthetic/assumed operator evidence cannot
  clear operator validity. Missing model means no forecast; UNKNOWN operational
  clearance and the absent external optimizer block execution.

All modes preserve prediction/optimization separation. No LLM sets a numerical
decision. See [fixture contract](route-rate-data-contract.md) for target governance.

## Geography/reference foundation

`data/reference/planning/location-scope-v1.json` is a scope catalog, not an
operational database. Countries Australia, US, Mozambique, Russia and Indonesia
are representable as origin scope but require resolved ports/terminals. The
destination scope represents Paradip, Visakhapatnam, Gangavaram, Gopalpur, Dhamra,
Haldia, Sagar and Sandheads. No country becomes a route endpoint automatically.

Existing DBCT/Hay Point, Paradip and Visakhapatnam evidence pointers are retained.
PARTIAL means reference files are present, not current/sufficient evidence or
operational acceptance. DBCT vessel acceptance remains UNKNOWN. Other names have
UNKNOWN / EVIDENCE_REQUIRED and no invented draft, berth, LOA, beam, handling
rates, coordinates or acceptance rules. Sagar and Sandheads remain separate
UNRESOLVED_AREA records; no berth or synonymous location semantics are inferred.
Named port identity resolution does not resolve routing coordinates or clearance.
The catalog adds no external factual claims beyond requested scope labels and
existing repository references. Maritime routes retain the existing analytical
approximation disclaimer; nothing here is a navigational passage plan.

## Cost-scope foundation

Each scope identifies CHARTERER, OWNER_OPERATOR or WHOLE_SYSTEM_ANALYTICAL
perspective and assigns **every component exactly once**: QUOTED_FREIGHT, BUNKER,
HIRE, PORT, BALLAST, WAITING, CARGO_HANDLING, INSURANCE and PENALTIES.

Each component is SEPARATE, INCLUDED_IN_FREIGHT, EXCLUDED or UNKNOWN, with an
explicit nullable evidence reference. Included costs require quoted freight to
be separately accounted; freight cannot include itself. UNKNOWNs are retained
and prevent resolved comparability. Missing evidence also prevents comparability.
This partition provides a later engine with an explicit double-counting boundary;
it calculates no dollars, assumes no charter-form cost allocations, and does not
resolve whole-system freight transfers automatically. TF-RC01 arithmetic is
unchanged.

## Next-phase prerequisites

Prompt 2 can build on these schemas and tests, but training/operational use still
requires authentic licensed or enterprise fixture evidence, verified source
lineage and rights, defensible chronological evaluation and model promotion,
resolved operational evidence, sourced economics, executable contract terms and
the later external optimizer. A schema-valid fixture file clears none of those
gates by itself. No private fixture data or recovered private model package is
committed by this phase.
