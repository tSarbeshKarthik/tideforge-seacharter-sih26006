"""Load explicit prototype policy and shock configuration from repository JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from domain.decision_intelligence import ObjectivePolicy, ShockOverlay
from domain.enums import RiskProfile

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_POLICY_PATH = (
    REPOSITORY_ROOT / "data" / "reference" / "decision" / "policy-profiles-v1.json"
)
DEFAULT_SHOCK_PATH = REPOSITORY_ROOT / "data" / "reference" / "decision" / "shock-presets-v1.json"


class DecisionConfigurationError(ValueError):
    """The checked-in decision policy configuration is unavailable or invalid."""


def _read(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DecisionConfigurationError(f"Invalid decision configuration: {path}") from exc
    if not isinstance(payload, dict):
        raise DecisionConfigurationError("Decision configuration must be a JSON object.")
    return payload


def load_objective_policies(
    path: Path = DEFAULT_POLICY_PATH,
) -> dict[RiskProfile, ObjectivePolicy]:
    payload = _read(path)
    if (
        payload.get("schema_version") != "1.0"
        or payload.get("classification") != "POLICY_CONFIGURATION"
        or payload.get("calibration_status") != "PROTOTYPE_NOT_EMPIRICALLY_CALIBRATED"
    ):
        raise DecisionConfigurationError("Policy metadata is missing or unsafe.")
    profiles = payload.get("profiles")
    if not isinstance(profiles, dict):
        raise DecisionConfigurationError("Policy profiles are missing.")
    expected = set(RiskProfile)
    if set(profiles) != {item.value for item in expected}:
        raise DecisionConfigurationError("Policy configuration must define every risk profile.")
    return {
        profile: ObjectivePolicy.model_validate(
            {"risk_profile": profile, **profiles[profile.value]}
        )
        for profile in expected
    }


def load_shock_presets(path: Path = DEFAULT_SHOCK_PATH) -> dict[str, ShockOverlay]:
    payload = _read(path)
    if (
        payload.get("schema_version") != "1.0"
        or payload.get("classification") != "SCENARIO_ASSUMPTION"
        or payload.get("current_conditions_claimed") is not False
    ):
        raise DecisionConfigurationError("Shock metadata is missing or unsafe.")
    shocks = payload.get("shocks")
    if not isinstance(shocks, dict):
        raise DecisionConfigurationError("Shock presets are missing.")
    return {
        name: ShockOverlay.model_validate({"shock_type": name, **value})
        for name, value in shocks.items()
    }
