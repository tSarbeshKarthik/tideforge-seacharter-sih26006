"""Regenerate the deterministic checked-in TF-RC01 result artifact."""

from __future__ import annotations

import argparse
from pathlib import Path

from reference_cases.tf_rc01 import DEFAULT_INPUT_PATH, DEFAULT_RESULT_PATH, run_tf_rc01


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_RESULT_PATH)
    arguments = parser.parse_args()
    result = run_tf_rc01(arguments.input)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        result.model_dump_json(indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
