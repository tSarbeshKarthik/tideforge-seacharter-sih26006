"""Rebuild the governed SeaCharter v6 candidate audit from an untrusted ZIP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from forecasting.seacharter_candidate import run_candidate_audit

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PACKAGE = (
    REPOSITORY_ROOT / "data" / "incoming" / "friends" / "SeaCharterAI_v6_FROZEN_v6.adding"
)
DEFAULT_OUTPUT = (
    REPOSITORY_ROOT
    / "data"
    / "reference"
    / "freight"
    / "evaluations"
    / "panamax_pi_h10_v6_3_retrospective.json"
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run_candidate_audit(args.package)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(args.output)


if __name__ == "__main__":
    main()
