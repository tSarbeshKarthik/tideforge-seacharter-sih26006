export const BASELINE_GOVERNANCE_COPY: string;
export const INDEX_UNIT_GUARD: string;

export interface DecisionPresentation {
  status: string;
  recommendation: string | null;
  fixationFraction: number | null;
  openFraction: number | null;
  strategyId: string | null;
  contractStructure: string | null;
  expectedCost: number | null;
  cvar95: number | null;
  objective: number | null;
  lateProbability: number | null;
  shortfallProbability: number | null;
  expectedWaitingDays: number | null;
  scenarioCount: number | null;
  randomSeed: number | null;
  fingerprint: string | null;
  operationallyExecutable: boolean;
}

export function decisionPresentation(payload: unknown): DecisionPresentation;
export function compareDecisionPresentations(
  basePayload: unknown,
  shockedPayload: unknown,
): {
  base: DecisionPresentation;
  shocked: DecisionPresentation;
  decisionChanged: boolean;
  expectedCostDelta: number | null;
  cvar95Delta: number | null;
  objectiveDelta: number | null;
  lateProbabilityDelta: number | null;
  shortfallProbabilityDelta: number | null;
};
export function presentationMode(mode: string): {
  label: string;
  tone: "live" | "warning";
};
export function loadingPresentation(state: string): string;
