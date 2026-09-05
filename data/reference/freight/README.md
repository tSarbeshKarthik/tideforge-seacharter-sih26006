# Freight dataset registry

`dataset_registry.json` is a metadata-only catalog of freight datasets that
have actually been imported and assessed. It remains intentionally empty
because no legitimate historical freight target dataset has been supplied.

`model_registry.json` is the corresponding evaluated-model catalog. It records
`TARGET_DATA_BLOCKED` and contains no entries: no model, final-test metric, or
calibration claim exists yet.

Registry entries must contain a validated manifest and readiness report. Raw
enterprise or licensed observations must never be copied into this registry or
returned through its API. Synthetic datasets belong under `data/synthetic/`
and require explicit synthetic flags and provenance.

`routes.json` contains stable route identities. Its initial Queensland-to-
Paradip coking-coal route is a TideForge internal reference only, explicitly not
a commercial benchmark code.

Untrusted files belong under `data/incoming/friends/`, which is gitignored
except for directory sentinels. Promotion requires verified provenance, rights,
schema, checksum, and source-specific review.
