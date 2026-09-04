# Freight dataset registry

`dataset_registry.json` is a metadata-only catalog of freight datasets that
have actually been imported and assessed. It is intentionally empty in Phase
C1 because no legitimate historical freight dataset has been supplied.

Registry entries must contain a validated manifest and readiness report. Raw
enterprise or licensed observations must never be copied into this registry or
returned through its API. Synthetic datasets belong under `data/synthetic/`
and require explicit synthetic flags and provenance.

`routes.json` contains stable route identities. Its initial Queensland-to-
Paradip coking-coal route is a TideForge internal reference only, explicitly not
a commercial benchmark code.
