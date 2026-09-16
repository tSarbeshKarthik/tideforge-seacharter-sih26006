"""External joint discrete futures; common random numbers, explicit dependence and source."""

from dataclasses import dataclass
from datetime import date

import numpy as np
from numpy.typing import NDArray

from decision.planning_identity import planning_hash
from domain.planning_inputs import ProcurementPlanRequest, ScenarioDimension
from domain.planning_results import ScenarioSummary

Array = NDArray[np.float64]


@dataclass(frozen=True)
class JointScenarios:
    request: ProcurementPlanRequest
    draws: dict[str, Array]
    summary: ScenarioSummary

    def values(
        self, dimension: ScenarioDimension, route_key: str, when: date, default: float
    ) -> Array:
        config = self.request.scenarios
        assert config is not None
        for variable in config.variables:
            if (
                variable.dimension == dimension
                and variable.route_key in (None, route_key)
                and variable.date_from <= when <= variable.date_to
            ):
                return self.draws[variable.variable_id]
        return np.full(config.count, default, dtype=np.float64)


def generate_joint_scenarios(r: ProcurementPlanRequest) -> JointScenarios | None:
    config = r.scenarios
    if config is None or (not config.variables and config.deterministic_assumption is None):
        return None
    evidence = [v.evidence for v in config.variables]
    if config.deterministic_assumption:
        evidence.append(config.deterministic_assumption)
    if config.dependence_evidence:
        evidence.append(config.dependence_evidence)
    if any(not e.usable(r.procurement) for e in evidence):
        return None
    rng = np.random.default_rng(config.seed)
    groups = {
        name: rng.random(config.count)
        for name in sorted({v.dependence_group for v in config.variables})
    }
    draws = {}
    for v in config.variables:
        # Distribution values are ordered quantiles; supplied probability/value pairs kept together.
        order = np.argsort(v.values)
        values = np.asarray(v.values)[order]
        cumulative = np.cumsum(np.asarray(v.probabilities)[order])
        cumulative[-1] = 1.0
        draws[v.variable_id] = values[np.searchsorted(cumulative, groups[v.dependence_group])]
    calibrated = (
        config.dependence_calibration == "CALIBRATED"
        and bool(config.variables)
        and all(v.calibration == "CALIBRATED" for v in config.variables)
    )
    summary = ScenarioSummary(
        configuration=config,
        status="READY",
        seed=config.seed,
        scenario_count=config.count,
        fingerprint=planning_hash([config, {k: v.tolist() for k, v in sorted(draws.items())}]),
        calibration_status="CALIBRATED_SCENARIOS" if calibrated else "ASSUMPTION_OR_STRESS",
        assumptions=(
            *(e.reference for e in evidence),
            "Unconfigured dimensions are deterministic at supplied baseline values.",
            "Shared uniform quantiles within named groups; independent uniforms between groups.",
        ),
    )
    return JointScenarios(r, draws, summary)
