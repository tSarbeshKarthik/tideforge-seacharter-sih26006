export const BASELINE_GOVERNANCE_COPY =
  "ML was not promoted because the governed persistence baseline remained stronger on the untouched chronological test.";

export const INDEX_UNIT_GUARD =
  "Panamax Index values remain index points. They are not a DBCT→Paradip freight rate and are never converted to USD/MT.";

const objectOrEmpty = (value) =>
  value !== null && typeof value === "object" && !Array.isArray(value) ? value : {};

const numberOrNull = (value) =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

export function decisionPresentation(payload) {
  const data = objectOrEmpty(payload);
  const selected = objectOrEmpty(data.selected_strategy);
  const score = objectOrEmpty(selected.score);
  const scenarioSet = objectOrEmpty(data.scenario_set);

  return {
    status: String(data.status ?? "UNAVAILABLE"),
    recommendation: data.recommendation == null ? null : String(data.recommendation),
    fixationFraction: numberOrNull(data.fixation_fraction),
    openFraction: numberOrNull(data.open_fraction),
    strategyId:
      selected.strategy_id == null
        ? data.selected_strategy_id == null
          ? null
          : String(data.selected_strategy_id)
        : String(selected.strategy_id),
    contractStructure:
      selected.contract_structure == null ? null : String(selected.contract_structure),
    expectedCost:
      numberOrNull(selected.expected_total_cost_usd) ??
      numberOrNull(data.expected_total_cost_usd),
    cvar95:
      numberOrNull(selected.cvar95_total_cost_usd) ??
      numberOrNull(data.cvar95_total_cost_usd),
    objective:
      numberOrNull(score.total_objective_usd) ?? numberOrNull(data.total_objective_usd),
    lateProbability:
      numberOrNull(selected.late_delivery_probability) ??
      numberOrNull(data.late_delivery_probability),
    shortfallProbability:
      numberOrNull(selected.supply_shortfall_probability) ??
      numberOrNull(data.supply_shortfall_probability),
    expectedWaitingDays:
      numberOrNull(selected.expected_waiting_days) ??
      numberOrNull(data.expected_waiting_days),
    scenarioCount:
      numberOrNull(scenarioSet.scenario_count) ?? numberOrNull(data.scenario_count),
    randomSeed: numberOrNull(scenarioSet.random_seed) ?? numberOrNull(data.random_seed),
    fingerprint:
      scenarioSet.scenario_set_fingerprint == null
        ? data.scenario_set_fingerprint == null
          ? null
          : String(data.scenario_set_fingerprint)
        : String(scenarioSet.scenario_set_fingerprint),
    operationallyExecutable: data.operationally_executable === true,
  };
}

export function compareDecisionPresentations(basePayload, shockedPayload) {
  const base = decisionPresentation(basePayload);
  const shocked = decisionPresentation(shockedPayload);
  const delta = (after, before) =>
    after == null || before == null ? null : after - before;

  return {
    base,
    shocked,
    decisionChanged:
      base.recommendation !== shocked.recommendation ||
      base.fixationFraction !== shocked.fixationFraction ||
      base.strategyId !== shocked.strategyId,
    expectedCostDelta: delta(shocked.expectedCost, base.expectedCost),
    cvar95Delta: delta(shocked.cvar95, base.cvar95),
    objectiveDelta: delta(shocked.objective, base.objective),
    lateProbabilityDelta: delta(shocked.lateProbability, base.lateProbability),
    shortfallProbabilityDelta: delta(
      shocked.shortfallProbability,
      base.shortfallProbability,
    ),
  };
}

export function presentationMode(mode) {
  if (mode === "LIVE_API") return { label: "API connected", tone: "live" };
  if (mode === "LIVE_API_PARTIAL") {
    return { label: "API partial · governed fallback active", tone: "warning" };
  }
  return { label: "Reference artifact fallback", tone: "warning" };
}

export function loadingPresentation(state) {
  if (state === "loading") return "Loading governed decision evidence…";
  if (state === "error") return "Decision service unavailable";
  return "Decision evidence ready";
}
