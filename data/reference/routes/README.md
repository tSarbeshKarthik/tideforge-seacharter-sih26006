# Maritime route references

This directory contains no synthetic operational data and no certified
navigational route.

- `maritime-endpoints.json` records provenance-backed location semantics: Hay
  Point Pilot Boarding Area Bravo and a Paradip port-level maritime reference.
- `scgraph-marnet-3.4.1.json` records the reviewed provider, immutable source
  commit, graph checksum, units, size, and licensing boundary.
- `tf-rc01-dbct-paradip.json` is a reproducible derived analytical result,
  explicitly labelled `Open-source maritime-route approximation`; it is retained
  as the Phase D2 history.
- `tf-rc01-dbct-paradip-v2.json` supersedes that artifact using Bravo at Hay
  Point while preserving explicit lineage and the remaining snap warning.

The full Marnet graph is not committed. Provision it explicitly with
`npm run py:provision:maritime`; runtime calculations load only the local
checksum-verified copy and do not access the network.

TideForge route distances generated from the open-source routing graph are
analytical approximations for procurement/voyage-economics modelling and are
not certified navigational routes or passage plans.
