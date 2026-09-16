"""Offline route-rate pipeline. No network fetch, default dataset, or production shortcut."""

import argparse
import json
from pathlib import Path

from forecasting.route_rate.identity import canonical_bytes
from forecasting.route_rate.registry import write_artifact
from forecasting.route_rate.source_io import TrainingInput
from forecasting.route_rate.training import TrainingConfig, TrainingOutcome, train_route_rate
from forecasting.route_rate_readiness import FixtureDataset


def run(dataset_path: Path, config_path: Path, output_dir: Path) -> TrainingOutcome:
    data = TrainingInput.model_validate_json(dataset_path.read_bytes())
    config = TrainingConfig.model_validate_json(config_path.read_bytes())
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError("Output directory must be new or empty; existing artifacts are immutable.")
    outcome = train_route_rate(
        tuple(FixtureDataset(s.source, s.rows) for s in data.sources),
        data.contexts,
        config,
        data.signals,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    if outcome.artifact is not None:
        write_artifact(outcome.artifact, output_dir)
    with (output_dir / "validation-report.json").open("xb") as stream:
        stream.write(canonical_bytes(outcome.report))
    return outcome


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset",
        type=Path,
        required=True,
        help="Source manifests, raw rows and PIT planning contexts (JSON).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Scope, execution mode, purpose, splits, features, policy and seed (JSON).",
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="New private/TEST_ONLY artifact directory."
    )
    args = parser.parse_args()
    try:
        result = run(args.dataset, args.config, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "status": result.report.promotion_status,
                "production_approved": result.report.production_approved,
                "claims_boundary": result.report.claims_boundary,
                "dataset_fingerprint": result.report.dataset_fingerprint,
            }
        )
    )


if __name__ == "__main__":
    main()
