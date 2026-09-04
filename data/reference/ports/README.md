# Indian port references

`paradip.json` is the last-known-valid normalized snapshot acquired from the
official Paradip Port Authority “Berth Specifications” page. It is real-world
authoritative reference data, not synthetic data.

Runtime API and feasibility code load this file and never depend on the live
website. Refresh it explicitly from the repository root:

```powershell
npm run py:refresh:paradip
```

The command parses a temporary candidate, validates semantic columns, positive
dimensions, identifier uniqueness, the critical Berth 03 record, record-set
drift, and source-date regression before an atomic replacement. A failed refresh
leaves the installed snapshot unchanged. `--allow-record-drift` exists for a
human-reviewed official berth-set change; it does not disable other guards.

The normalized semantic-content checksum and source locator are embedded in the snapshot.
The curated HTML in `services/intelligence/tests/fixtures/` preserves the
official table facts and span semantics for offline parser regression tests.

`visakhapatnam.json` is the layered last-known-valid Visakhapatnam Port
Authority snapshot. It retains the static 26-entry berth table separately from
current Marine Department restrictions and operational cargo evidence. Refresh
it explicitly with `npm run py:refresh:visakhapatnam`; a checksum change to the
scanned Marine restriction document fails closed for manual transcription
review. Runtime API requests never fetch the official website.
