# Reference Data — TideForge

Static reference tables: port codes, vessel class definitions, route codes, country codes.

Rules:
- Real-world reference facts must have authoritative or public-third-party provenance.
- Changes require a PR and provenance update.
- Synthetic scenario artifacts are allowed only under `scenarios/`, with explicit
  `SYNTHETIC` provenance and non-decision-safe warnings on every boundary.

Phase B1 adds the versioned Paradip berth snapshot under `ports/` and the
machine-readable `source_registry.json`. Phase D2 adds authoritative port-level
endpoint references and immutable routing-network metadata under `routes/`.
The graph itself is provisioned outside the repository. Phase D3 adds a
versioned synthetic TF-RC01 input/result pair under `scenarios/`; neither is an
observed voyage or market record.
