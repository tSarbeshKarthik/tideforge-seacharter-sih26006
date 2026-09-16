"""Generate the committed SYNTHETIC_PIPELINE_VALIDATION_ONLY report via the real offline CLI path.

All synthetic runtime artifacts and transport inputs live in an automatically
removed temporary directory. Only the requested, clearly labelled report remains.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from forecasting.route_rate.identity import canonical_bytes
from forecasting.route_rate.source_io import SourceInput, TrainingInput
from scripts.train_route_rate_model import run
from tests.route_rate_samples import synthetic_pipeline_inputs


def generate(report_path: Path) -> None:
    sources, contexts, config = synthetic_pipeline_inputs()
    data = TrainingInput(
        sources=tuple(SourceInput(source=s.source, rows=s.rows) for s in sources), contexts=contexts
    )
    with TemporaryDirectory(prefix="tideforge-TEST_ONLY-route-rate-") as directory:
        root = Path(directory)
        (root / "input.json").write_bytes(canonical_bytes(data))
        (root / "config.json").write_bytes(canonical_bytes(config))
        result = run(root / "input.json", root / "config.json", root / "output")
        assert not result.report.production_approved
        assert result.report.claims_boundary == "SYNTHETIC_PIPELINE_VALIDATION_ONLY"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(result.report.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    generate(parser.parse_args().report)
