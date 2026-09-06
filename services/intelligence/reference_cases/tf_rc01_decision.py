"""Deterministic TF-RC01 charter-decision reference scenario."""

from __future__ import annotations

from pathlib import Path

from decision.serving import evaluate_serving_decision
from domain.decision_intelligence import CharterDecisionRequest, CharterDecisionResult

DEFAULT_INPUT_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "reference"
    / "scenarios"
    / "tf-rc01-decision-v1-input.json"
)


def load_tf_rc01_decision_request(
    path: Path = DEFAULT_INPUT_PATH,
) -> CharterDecisionRequest:
    """Load explicit prototype assumptions; do not fetch or infer market inputs."""
    return CharterDecisionRequest.model_validate_json(path.read_text(encoding="utf-8"))


def run_tf_rc01_decision(path: Path = DEFAULT_INPUT_PATH) -> CharterDecisionResult:
    """Recompute the reference decision from its checked-in input and fixed seed."""
    return evaluate_serving_decision(load_tf_rc01_decision_request(path))
