# Visakhapatnam authoritative berth reference and feasibility

**Phase:** Recovery B3

**Publisher:** Visakhapatnam Port Authority (VPA)

**Quality:** `AUTHORITATIVE`

**Synthetic:** `false`

## Sources and freshness

The installed snapshot uses only official VPA material:

- [Berths / Berth Particulars](https://vpt.shipping.gov.in/Template/navigateTemplate/gnt/QmVydGhz):
  26 static source entries retrieved 4 September 2026. The page states no
  publication or effective date, so both remain `null`.
- [Marine restrictions and allowable drafts](https://vpt.shipping.gov.in/admin_assets/uploads/1776252243_periodical_drafts_april2026.pdf):
  Marine Department document dated 2 April 2026. The PDF is image-based; the
  reviewed VGCB transcription is bound to its exact SHA-256 and a changed file
  is rejected pending manual review.
- [Berthing Programme, 4 September 2026](https://vpt.shipping.gov.in/admin_assets/uploads/1788489374_Berthing_Programme_Working__Expected_Vessels_10_4.pdf):
  direct operational evidence that `COKING COAL` was assigned to `[VGCB]`.
- [Our Business](https://vpt.shipping.gov.in/Template/navigateTemplate/gnt/T3VyIEJ1c2luZXNz):
  port-level 17 degrees 41 minutes N, 83 degrees 18 minutes E coordinate. It is
  stored strictly as `PORT_REFERENCE_POINT` for later economic/model use.

Retrieval time, source-reported date, and operational effective date are
different fields. No unstated effective date is inferred.

## Layering and precedence

`STATIC_BERTH_REFERENCE` preserves the complete source row and is never
overwritten. `CURRENT_OPERATIONAL_RESTRICTION` is a separate overlay. During
feasibility, each current non-null physical field takes precedence over the
corresponding static value; absent current fields fall back to the static layer.
Every applied field reports its selected layer and source.

Operational cargo proof is a third layer,
`OPERATIONAL_CARGO_EVIDENCE`. Port identity/reference-coordinate evidence is
kept separately. These generic contracts and the loader registry can accept
additional Indian ports without embedding VPA-specific branching in the
feasibility engine.

## Normalization and VGCB

The snapshot assigns stable IDs `VPA-BERTH-01` through `VPA-BERTH-26` and
preserves source names, harbour grouping, cargo/equipment wording, static
dimensions, remarks, and provenance. Multiple physical values in the combined
OB1/OB2 static row cannot safely identify one limit, so those normalized fields
remain `null`.

For `VPA-BERTH-24` (VGCB), the static source states 300 m LOA, 18.10 m draft,
`Coal`, and a fully mechanised coal terminal. Generic `Coal` is deliberately not
equated with coking coal. The 4 September programme supplies the separate,
direct basis for `COKING_COAL` compatibility.

The current Marine overlay establishes the reviewed VGCB row as 300 m LOA,
50 m beam, 18.1 m draft, tide 1.0 m, and labelled for 200,000 DWT. The DWT label
is retained as a configuration reference, not fabricated into a universal hard
maximum.

## Contextual restrictions

The generic engine models these source-derived VGCB conditions:

- the stated 1.0 m tide requirement;
- higher draft only on a suitable rising tide, case by case;
- two pilots above 270 m LOA or above 42 m beam in the Outer Harbour;
- two pilots for night movements above 75,000 DWT at VGCB;
- at least 45 m clearance between vessel sterns at VGCB and OB-I;
- the reciprocal rule that when a Capesize vessel is at either VGCB or OB-I,
  the vessel at the other berth is limited to 260 m LOA.

No adjacent-berth vacancy is assumed. Missing movement, tide, pilot, adjacent
occupancy, clearance, class, or LOA context produces `UNKNOWN` when the rule
cannot be resolved. A caller-reported arrangement remains `CONDITIONAL` where
port-authority confirmation is still required. No tide prediction, class-to-
dimension inference, or DWT-to-dimension inference is performed.

Aggregation is fixed: `REJECTED > UNKNOWN > CONDITIONAL > FEASIBLE`.

## Refresh and drift safety

Run `npm run py:refresh:visakhapatnam` explicitly. The provider fetches over
allowlisted HTTPS, validates media type and size, parses a candidate, applies
semantic and checksum guards, reloads a sibling temporary file through Pydantic,
then atomically replaces the installed snapshot. Failure preserves the last
known valid artifact.

Guards cover the missing table/link, changed 26-entry sequence, malformed
dimensions, duplicate identifiers, VGCB disappearance or critical-field drift,
Marine/programme checksum change, coking-coal evidence disappearance,
non-authoritative/synthetic provenance, and source-date regression. Tests use
curated offline source fixtures and never access the network.

## India-first boundary and disclaimer

Visakhapatnam is modeled as an Indian East Coast destination for steel-sector
bulk-import procurement, freight efficiency, supply resilience, and maritime
competitiveness. This phase adds no route, voyage, cost, forecast, simulation,
optimization, charter decision, or additional port ingestion.

TideForge is decision support only. It is **not** navigation software, pilotage
authorization, berth booking, vessel acceptance, or port clearance. Users must
confirm all operational facts with the current VPA and responsible maritime
authorities.
