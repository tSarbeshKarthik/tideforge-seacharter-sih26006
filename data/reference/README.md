# Reference Data — TideForge

Static reference tables: port codes, vessel class definitions, route codes, country codes.

Rules:
- Must have authoritative or public_third_party provenance
- Changes require a PR and provenance update
- Do not place synthetic data here

Phase B1 adds the versioned Paradip berth snapshot under `ports/` and the
machine-readable `source_registry.json`. Phase D2 adds authoritative port-level
endpoint references and immutable routing-network metadata under `routes/`.
The graph itself is provisioned outside the repository; the checked-in TF-RC01
result is explicitly labelled an open-source analytical approximation. No
synthetic records are stored here.
