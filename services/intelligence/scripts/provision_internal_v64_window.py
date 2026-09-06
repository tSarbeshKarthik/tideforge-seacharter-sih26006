"""Provision one approved OLD archived input window; no fitting or fresh reads."""

import hashlib
import json
from pathlib import Path

from forecasting.panamax_v64 import CANDIDATE_ID, CUTOFF, SOURCES
from forecasting.seacharter_candidate import EXPECTED_BDI_SHA256, load_bdi_csv

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = ROOT / "data/reference/freight"


def main() -> None:
    payload = (ROOT / "data/incoming/friends/BDI_data (1).csv").read_bytes()
    if hashlib.sha256(payload).hexdigest() != EXPECTED_BDI_SHA256:
        raise ValueError("Only the approved old Mendeley bytes may provision serving input.")
    data = load_bdi_csv(payload)
    if data.dates[-1] != CUTOFF:
        raise ValueError("Unexpected training-history cutoff.")
    window = {
        "schema_version": "1.0",
        "input_evidence": "ARCHIVED_MENDELEY_WINDOW_NOT_CURRENT_MARKET",
        "source_sha256": EXPECTED_BDI_SHA256,
        "dataset_doi": "10.17632/t76ckh2ygg.1",
        "licence": "CC-BY-4.0",
        "attribution": "Totakura, Bangar Raju (2020), baltic dry index freight rates47, V1.",
        "availability_assumption": "End of published session; release vintages unavailable",
        "rows": [
            {"Date": data.dates[p].isoformat(), **{n: float(data.values[n][p]) for n in SOURCES}}
            for p in range(len(data.dates) - 61, len(data.dates))
        ],
    }
    window_bytes = (json.dumps(window, indent=2, sort_keys=True) + "\n").encode()
    (REFERENCE / "panamax_v64_archived_window.json").write_bytes(window_bytes)
    manifest_bytes = (REFERENCE / "panamax_pi_h10_v64_frozen.json").read_bytes()
    registry = {
        "candidate_id": CANDIDATE_ID,
        "official_serving": False,
        "internal_serving": True,
        "internal_status": "INTERNAL_ML_WINNER",
        "external_validation_status": "USAGE_RIGHTS_UNRESOLVED",
        "frozen_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "artifact_sha256": json.loads(manifest_bytes)["model_artifact"]["sha256"],
        "archived_window_sha256": hashlib.sha256(window_bytes).hexdigest(),
    }
    (REFERENCE / "internal_model_registry.json").write_bytes(
        (json.dumps(registry, indent=2, sort_keys=True) + "\n").encode()
    )


if __name__ == "__main__":
    main()
