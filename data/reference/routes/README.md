# Maritime route references

This directory contains no synthetic operational data and no certified
navigational route.

- `maritime-endpoints.json` records provenance-backed port-level coordinates.
- `scgraph-marnet-3.4.1.json` records the reviewed provider, immutable source
  commit, graph checksum, units, size, and licensing boundary.
- `tf-rc01-dbct-paradip.json` is a reproducible derived analytical result,
  explicitly labelled `Open-source maritime-route approximation`.

The full Marnet graph is not committed. Provision it explicitly with
`npm run py:provision:maritime`; runtime calculations load only the local
checksum-verified copy and do not access the network.

TideForge route distances generated from the open-source routing graph are
analytical approximations for procurement/voyage-economics modelling and are
not certified navigational routes or passage plans.
