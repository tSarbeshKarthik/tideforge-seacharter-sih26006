# TF-RC01 — Prototype reference voyage

> **Reference:** `TF-RC01-BASE`, version `1.0`
>
> **Demand type:** synthetic procurement/reference scenario
>
> **Status:** deterministic analytical validation only
>
> **Updated:** Recovery Phase D3 — 2026-09-05

> **Prototype scenario result — not an observed SAIL voyage, market freight
> rate, charter quote, or Baltic assessment.**

## Purpose and evidence boundary

TF-RC01 proves that TideForge can pass a fully explicit reference vessel through
authoritative feasibility checks and then through the deterministic voyage-
economics engine. The procurement requirement, vessel, speed, productivity,
waiting, consumption, bunker price, hire and cost lines are all synthetic
`SCENARIO_ASSUMPTION` inputs. They are not SAIL, Ministry of Steel, tender,
fixture, invoice, tariff or live-market records.

The scenario ledger separates three classes:

- `AUTHORITATIVE_OBSERVED`: established port, terminal, berth and endpoint facts,
  plus the provenance-backed analytical route result.
- `SCENARIO_ASSUMPTION`: supplied synthetic values required for a deterministic
  calculation.
- `UNKNOWN`: unresolved facts kept null, including an exact Paradip pilot
  coordinate, DBCT legal vessel limits and any actual commercial-voyage evidence.

Future authorized enterprise inputs can replace assumptions in the versioned
input artifact without rewriting the feasibility or economics engines.

## Route and endpoint semantics

The original Phase D2 route remains at
`data/reference/routes/tf-rc01-dbct-paradip.json`. Phase D3 adds the superseding
`data/reference/routes/tf-rc01-dbct-paradip-v2.json`; the old artifact is not
overwritten.

| Field | Phase D3 value | Meaning |
|---|---:|---|
| Hay Point endpoint | 21°13.3′ S, 149°21.2′ E | Official Pilot Boarding Area Bravo; `PILOT_BOARDING_REFERENCE` |
| Paradip endpoint | 20°15′58.63″ N, 86°40′27.34″ E | Official port location; `PORT_LEVEL_MARITIME_REFERENCE`, not an exact pilot point |
| Provider/network | SCGraph 3.4.1 / checksum-pinned Marnet | Open-source analytical graph |
| Distance | 4,916.595275967742440604751620 NM | `MARITIME_ROUTE_APPROXIMATION` |
| Distance | 9,105.534451092259 km | Provider output |
| Hay Point snap | 38.58812233539595032397408207 NM | Still exceeds the 25 NM review threshold |
| Paradip snap | 16.89059959316904967602591793 NM | Below the review threshold |
| Fingerprint | `db8f3bcf2b7459c8d876ccbf65088b783d0d0a2213ebe2bc9709f74b5f594895` | Reproducible result identity |

Bravo improves the Hay Point snap by 2.89446541336570194384449244 NM relative
to the old 41.48258774876165226781857451 NM snap. The warning remains because
the improvement does not bring the graph snap within tolerance. The route is
not a berth-to-berth distance, navigational waypoint sequence or passage plan.

## Synthetic reference vessel and feasibility

`TF-SYN-PANAMAX-01` is not a real ship and is not representative of all Panamax
vessels. It has no IMO number. Its supplied scenario particulars are 82,000 DWT,
229.0 m LOA, 32.26 m beam and 14.0 m laden draft.

Feasibility is always evaluated before economics:

| Location | Result | Reason |
|---|---|---|
| DBCT Berth 1 | `UNKNOWN` | Commodity matches, but admissible LOA/beam/draft limits are unpublished; design depth and design-vessel tonnage are not promoted to legal limits. |
| Paradip PPA Berth 03 | `FEASIBLE` | Coking coal and the supplied dimensions fit the installed authoritative berth limits. |
| Aggregate gate | `UNKNOWN` | Analytical economics is allowed with caveats; operational clearance is false. |

A `REJECTED` material feasibility result blocks economics entirely. `UNKNOWN` or
`CONDITIONAL` permits analytical calculation only and remains visible in output.

## Base-case scenario assumptions

| Input | Synthetic scenario value |
|---|---:|
| Parcel | 75,000 MT coking coal |
| Laden speed | 12.5 kn |
| Loading / discharge | 4,000 / 3,000 MT/h |
| Loading / discharge / other wait | 12 / 18 / 6 h |
| VLSFO consumption | 30 MT/day laden; 5 working; 3 idle |
| VLSFO price | USD 650/MT |
| Time-charter hire | USD 20,000/day, derived total-voyage days |
| Origin port costs | USD 115,000 in explicit synthetic lines |
| Destination port costs | USD 115,000 in explicit synthetic lines |
| Transit / commercial adjustment / other | Explicit synthetic zero assumptions |

No ballast leg is included. No missing charge is silently converted to zero.
All zero sections are explicit scenario confirmations. The input remains ready
for later sensitivity variation because values live in the artifact, not engine
constants. Phase D3 does not implement Monte Carlo.

## Deterministic analytical result

| Output | Result |
|---|---:|
| Laden sea time | 16.38865091989247480201583873 days |
| Loading / discharge time | 0.78125 / 1.041666666666666666666666667 days |
| Total waiting | 1.5 days |
| Total voyage time | 19.71156758655914146868250540 days |
| Known-cost subtotal | USD 952,659.5238357527546796256299 |
| Complete scenario total | USD 952,659.5238357527546796256299 |
| Implied voyage economic cost | USD 12.70212698447670339572834173 per delivered MT |
| Economics completeness | `COMPLETE` |
| Operationally executable | `false` |
| Market freight rate | `null` |
| Quoted market freight | `null` |

“Complete” means every cost section required by this synthetic calculation is
explicitly populated or explicitly confirmed zero. It does not mean the values
are commercially verified, decision-safe, or complete for a real fixture. The
classification ledger is 55% synthetic (11 of 20 classified records).

## Artifacts and API

- Input: `data/reference/scenarios/tf-rc01-base-v1-input.json`
- Result: `data/reference/scenarios/tf-rc01-base-v1-result.json`
- Read-only API: `GET /v1/reference-cases/tf-rc01`
- Regeneration: `python -m scripts.generate_tf_rc01_reference_case`

The API serves the checked-in validated artifact and performs no live lookup.
The result includes route lineage, both feasibility results, timeline, fuel and
cost-line breakdowns, assumption ledger, missing inputs, provenance, synthetic
percentage, generated timestamp and engine versions.

## Decision-support disclaimer

TF-RC01 is not navigation software, terminal clearance, vessel acceptance,
freight forecasting, charter optimization, a FIX/WAIT/PARTIAL_FIX decision, or
evidence of savings. Port, terminal, pilotage and maritime authorities retain
responsibility for operational approval.

## Decision scenario extension

`data/reference/scenarios/tf-rc01-decision-v1-input.json` adds a separately
governed 5,000-scenario charter decision demonstration. It reuses the synthetic
reference vessel, voyage durations, bunker cost and port-cost subtotal while
keeping independently supplied USD/MT commercial terms and every probability
as `SCENARIO_ASSUMPTION`. The optimizer recomputes it through
`GET /v1/reference-cases/tf-rc01/decision`.

The checked result summary is
`data/reference/scenarios/tf-rc01-decision-v1-result-summary.json`; the API
recomputes the complete typed result from the input rather than trusting the
summary as an execution source.

This extension does not change the base voyage result above. It remains
analytical because DBCT operating acceptance limits are unresolved. Its banner
is: **Prototype decision scenario — not an actual SAIL chartering
recommendation or verified savings claim.**
