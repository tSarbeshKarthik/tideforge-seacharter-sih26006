import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

import {
  BASELINE_GOVERNANCE_COPY,
  INDEX_UNIT_GUARD,
  compareDecisionPresentations,
  decisionPresentation,
  loadingPresentation,
  presentationMode,
} from "../src/lib/demo-model.mjs";

const API_DECISION = {
  status: "DECIDED",
  recommendation: "FIX",
  fixation_fraction: 1,
  open_fraction: 0,
  operationally_executable: false,
  selected_strategy: {
    strategy_id: "TF-RC01-SPOT-FIX-100",
    contract_structure: "SPOT",
    expected_total_cost_usd: 2_116_732.16,
    cvar95_total_cost_usd: 3_455_321.75,
    late_delivery_probability: 0,
    supply_shortfall_probability: 0.0214,
    expected_waiting_days: 2.67,
    score: { total_objective_usd: 2_776_968.52 },
  },
  scenario_set: {
    scenario_count: 5_000,
    random_seed: 26_006,
    scenario_set_fingerprint: "a".repeat(64),
  },
};

test("maps the full API decision without changing units or values", () => {
  const view = decisionPresentation(API_DECISION);
  assert.equal(view.recommendation, "FIX");
  assert.equal(view.fixationFraction, 1);
  assert.equal(view.expectedCost, 2_116_732.16);
  assert.equal(view.cvar95, 3_455_321.75);
  assert.equal(view.scenarioCount, 5_000);
  assert.equal(view.operationallyExecutable, false);
});

test("maps the verified static result summary presentation mode", () => {
  const view = decisionPresentation({
    status: "DECIDED",
    recommendation: "FIX",
    fixation_fraction: 1,
    selected_strategy_id: "TF-RC01-SPOT-FIX-100",
    expected_total_cost_usd: 123,
    scenario_count: 5_000,
  });
  assert.equal(view.strategyId, "TF-RC01-SPOT-FIX-100");
  assert.equal(view.expectedCost, 123);
  assert.equal(view.cvar95, null);
});

test("labels live, partial, and reference fallback modes explicitly", () => {
  assert.equal(presentationMode("LIVE_API").label, "API connected");
  assert.match(presentationMode("LIVE_API_PARTIAL").label, /fallback active/);
  assert.equal(
    presentationMode("REFERENCE_ARTIFACT_FALLBACK").label,
    "Reference artifact fallback",
  );
});

test("detects a retained decision while preserving shocked deltas", () => {
  const shocked = structuredClone(API_DECISION);
  shocked.selected_strategy.expected_total_cost_usd += 100_000;
  const comparison = compareDecisionPresentations(API_DECISION, shocked);
  assert.equal(comparison.decisionChanged, false);
  assert.equal(comparison.expectedCostDelta, 100_000);
});

test("detects a recommendation or fixation change", () => {
  const shocked = structuredClone(API_DECISION);
  shocked.recommendation = "PARTIAL_FIX";
  shocked.fixation_fraction = 0.6;
  assert.equal(
    compareDecisionPresentations(API_DECISION, shocked).decisionChanged,
    true,
  );
});

test("all six governed shock presets are wired through the API proxy", async () => {
  const artifact = JSON.parse(
    await readFile("../../data/reference/decision/shock-presets-v1.json", "utf8"),
  );
  assert.deepEqual(Object.keys(artifact.shocks).sort(), [
    "CYCLONE_DISRUPTION",
    "FREIGHT_DROP",
    "FREIGHT_SURGE",
    "FUEL_SURGE",
    "PORT_CONGESTION",
    "SUPPLY_TIGHTNESS",
  ]);
  assert.deepEqual(artifact.shocks.FREIGHT_DROP.changes, {
    freight_rate_change_addition: -0.4,
    vessel_availability_probability_addition: 0.1,
  });
  assert.match(
    artifact.shocks.FREIGHT_DROP.description,
    /HYPOTHETICAL STRESS\/OPPORTUNITY SCENARIO/,
  );
  const proxy = await readFile("src/app/api/tideforge/shock/route.ts", "utf8");
  assert.match(proxy, /\/v1\/decisions\/charter\/shock/);
  assert.match(proxy, /base_request/);
  assert.match(proxy, /shock_type/);
});

test("research and synthetic boundaries are prominent in rendered surfaces", async () => {
  const viewSource = await readFile("src/components/demo-views.tsx", "utf8");
  assert.match(viewSource, /RESEARCH EVALUATION ONLY/);
  assert.match(viewSource, /SYNTHETIC ASSUMPTIONS/);
  assert.match(viewSource, /not an actual SAIL chartering recommendation/);
  assert.match(viewSource, /Verified realized savings/);
  assert.match(viewSource, /SCENARIO_ASSUMPTION · NOT A FORECAST OR CURRENT MARKET CONDITION/);
});

test("baseline winner wording states the measured governance result", () => {
  assert.match(BASELINE_GOVERNANCE_COPY, /ML was not promoted/);
  assert.match(BASELINE_GOVERNANCE_COPY, /persistence baseline remained stronger/);
  assert.doesNotMatch(BASELINE_GOVERNANCE_COPY, /accuracy percentage/i);
});

test("Panamax Index guard prohibits route-rate conversion", async () => {
  assert.match(INDEX_UNIT_GUARD, /remain index points/);
  assert.match(INDEX_UNIT_GUARD, /never converted to USD\/MT/);
  const viewSource = await readFile("src/components/demo-views.tsx", "utf8");
  assert.doesNotMatch(viewSource, /money\(distribution\[/);
});

test("loading and unavailable presentation states are judge-safe", () => {
  assert.match(loadingPresentation("loading"), /Loading governed decision evidence/);
  assert.equal(loadingPresentation("error"), "Decision service unavailable");
  assert.equal(loadingPresentation("ready"), "Decision evidence ready");
});
