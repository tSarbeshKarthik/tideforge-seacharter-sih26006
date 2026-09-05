# Port of Hay Point and DBCT authoritative reference

**Phase:** Recovery B2

**Operational-data quality:** `AUTHORITATIVE`

**Operational data synthetic:** `false`

## India-first purpose

TideForge models this Australian origin only to support coking-coal procurement
and vessel-chartering decisions for Indian steel producers importing through
India's East Coast ports. It is not an Australian port-analytics product.

## Port and terminal hierarchy

`PORT-HAY-POINT` identifies the **Port of Hay Point**, Queensland, Australia.
`DBCT` identifies **Dalrymple Bay Coal Terminal**, a terminal within that port.
The identifiers and API contracts deliberately prevent those names from being
treated as interchangeable. No authoritative reference coordinate was needed
for the verified Phase B2 terminal facts, so the B2 terminal artifact's
`reference_point` remains `null`.

Phase D3 registers Queensland Government **Pilot Boarding Area Bravo** at
21°13.3′ S, 149°21.2′ E as an authoritative `PILOT_BOARDING_REFERENCE`. The
source identifies Bravo as the default pilot boarding position for arrivals and
states that vessels must not approach closer to the berths than pilot boarding
positions without a port pilot aboard. This is a maritime-access reference, not
a DBCT berth, shiploader, official ocean-route waypoint, certified route point,
or retroactive amendment to the B2 terminal snapshot. Its independent provenance
is retained in `data/reference/routes/maritime-endpoints.json`.

## Official sources and freshness

- DBCT's official [Requirements for Vessels at DBCT](https://www.dbct.com.au/requirements-for-vessels-at-dbct)
  supplies the wharf and shiploader tables.
- DBCT's official [home](https://www.dbct.com.au/home) page directly supports
  the narrow `COKING_COAL` normalization.
- DBCT's official [history](https://www.dbct.com.au/history) page establishes
  the terminal/port hierarchy.
- DBCT's official [shipping documents](https://www.dbct.com.au/shipping-documents)
  page locates the Terminal Information Booklet V7.2.
- The Queensland Department of Transport and Main Roads
  [Port of Hay Point procedures catalog](https://www.publications.qld.gov.au/dataset/hay-point-port-procedures-and-information-for-shipping)
  provides the official port identity and procedures-document locator.

The DBCT web pages do not state a publication/update date for the parsed facts,
so their `source_updated_date` and all unstated `effective_date` fields remain
`null`. The Queensland catalog resource reported 2 July 2026 as its modification
date; this is retained as an update date, not reinterpreted as an operational
effective date. Retrieval timestamps record TideForge acquisition separately.

North Queensland Bulk Ports material was sought, but direct automated access was
blocked by its web protection during this phase. No NQBP fact was inferred or
copied from a secondary source.

## Exact engineering semantics

The four normalized DBCT berths retain source **design depths**: Berths 1–2 at
19.6 m LAT and Berths 3–4 at 19.0 m LAT. These are
`BERTH_DESIGN_DEPTH`, never maximum admissible vessel draft. The shared minimum
14.9 m LAT `CHANNEL_DEPTH_AT_BERTH` and 13.1 m LAT
`NON_CHANNEL_MANOEUVRING_DEPTH` remain separate physical references. None is a
standalone draft, tide, or under-keel-clearance rule.

The source's 220,000 t **Design Vessel Maximum** is stored as
`DESIGN_VESSEL_MAXIMUM` with `UNSPECIFIED_TONNES` basis and
`is_absolute_legal_dwt_limit=false`. It cannot safely be converted into a hard
DWT acceptance limit.

Published Shiploader 1–3 rates (7,200, 7,600, and 8,650 tonnes/hour) are stored
as `PUBLISHED_EQUIPMENT_LOADING_RATE`. They are not guaranteed rates, historical
averages, or expected commercial productivity. The source table does not assign
individual shiploaders to individual berths, so that applicability stays empty.

## Provider, runtime, and refresh boundary

`DbctTerminalDataProvider` is the only live acquisition boundary. It allow-lists
official HTTPS hosts and accepted media types, bounds response size, parses
semantic tables with span support, validates the candidate Pydantic snapshot,
and installs `data/reference/terminals/dbct.json` atomically.

Runtime APIs load only the repository's last-known-valid artifact. Run
`npm run py:refresh:dbct` as an explicit developer action. Missing source
sections, changed berth/loader sets, malformed values, lost semantic labels,
duplicate identifiers, source-date regression, and unsupported hard-limit
promotion reject the candidate and preserve the previous snapshot. Tests use
curated offline fixtures and make no network calls.

## Compatibility limitations

The compatibility engine can confirm the direct coking-coal mapping. It does not
infer vessel particulars from class, DWT, or cargo quantity. Published design
depths do not establish admissible draft, and the design-vessel value does not
establish legal DWT acceptance. Missing limits therefore return `UNKNOWN`, while
the design reference returns only `CONDITIONAL` with an explicit terminal-
confirmation requirement. An unsupported commodity is `REJECTED`.

## Disclaimer

This system provides procurement/logistics decision support. It is not navigation
software, pilotage guidance, terminal clearance, vessel acceptance authority, or
safety-of-navigation advice. Current terminal and maritime authorities remain
the source of operational approval.
