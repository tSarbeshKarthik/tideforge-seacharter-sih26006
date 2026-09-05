# Freight dataset registry

`dataset_registry.json` is a metadata-only catalog of assessed freight
datasets. The installed PI target is the public CC BY 4.0 Mendeley Data version
1 research dataset at DOI `10.17632/t76ckh2ygg.1`; it is
`READY_WITH_WARNINGS` and `RESEARCH_EVALUATION_ONLY`. Raw observations are not
stored here.

`supporting_source_registry.json` records the immutable import metadata,
missingness, provenance status, and target compatibility of audited external
feature sources. Approval in this registry applies only to supporting-feature
use and never promotes an unresolved freight target.

`model_registry.json` pins the derived model/evaluation checksums and research
limitations. The installed historical Panamax PI artifact is
`BASELINE_WINNER`, serves only archived final-holdout as-of snapshots, and is
not a live, route-rate, SAIL, enterprise, or licensed Baltic production model.

`mendeley_t76ckh2ygg_v1_validation.json` preserves the official metadata,
official and received checksums, exact semantic comparison result, index
semantics, null counts, use policy, and required attribution. `evaluations/`,
`models/`, and `panamax_pi_h14_research_artifact.json` contain only derived
research artifacts permitted by CC BY 4.0; the raw XLS/CSV remain ignored.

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
