import { NextResponse } from "next/server";

import {
  cloneWithReplayDates,
  intelligenceFetch,
  readReferenceJson,
} from "@/lib/server-data";
import type { DemoEnvelope, EndpointState, JsonRecord } from "@/lib/demo-types";

export const dynamic = "force-dynamic";

interface SettledApi {
  value: JsonRecord | null;
  state: EndpointState;
}

async function settle(promise: Promise<JsonRecord>): Promise<SettledApi> {
  try {
    return { value: await promise, state: { status: "LIVE" } };
  } catch (error) {
    return {
      value: null,
      state: {
        status: "UNAVAILABLE",
        detail: error instanceof Error ? error.message : "Endpoint unavailable",
      },
    };
  }
}

export async function GET(): Promise<NextResponse> {
  try {
    const [
      decisionInput,
      fallbackDecision,
      fallbackReferenceCase,
      forecastEvaluation,
      shockPresets,
    ] = await Promise.all([
      readReferenceJson("data/reference/scenarios/tf-rc01-decision-v1-input.json"),
      readReferenceJson(
        "data/reference/scenarios/tf-rc01-decision-v1-result-summary.json",
      ),
      readReferenceJson("data/reference/scenarios/tf-rc01-base-v1-result.json"),
      readReferenceJson(
        "data/reference/freight/evaluations/panamax_pi_h14_future_index_level.json",
      ),
      readReferenceJson("data/reference/decision/shock-presets-v1.json"),
    ]);

    const forecastRequest: JsonRecord = {
      dataset_id: "MENDELEY-T76CKH2YGG-V1-PI",
      model_id: "gradient-boosting-panamax-pi-h14",
      target_series_id: "PI",
      target_measure: "MARKET_INDEX",
      target_unit: "INDEX_POINTS",
      route_id: null,
      vessel_class: "PANAMAX",
      as_of: "2019-07-11T00:00:00Z",
      horizon_observations: 14,
    };

    const [decisionApi, referenceApi, forecastApi, replayApi] = await Promise.all([
      settle(intelligenceFetch("/v1/reference-cases/tf-rc01/decision")),
      settle(intelligenceFetch("/v1/reference-cases/tf-rc01")),
      settle(intelligenceFetch("/v1/freight/forecast", forecastRequest)),
      settle(
        intelligenceFetch(
          "/v1/decisions/charter/historical-replay",
          cloneWithReplayDates(decisionInput),
        ),
      ),
    ]);

    const decision = decisionApi.value ?? fallbackDecision;
    const referenceCase = referenceApi.value ?? fallbackReferenceCase;
    const liveCount = [decisionApi, referenceApi, forecastApi, replayApi].filter(
      (item) => item.value !== null,
    ).length;
    const dataMode: DemoEnvelope["dataMode"] =
      liveCount === 4
        ? "LIVE_API"
        : liveCount > 0
          ? "LIVE_API_PARTIAL"
          : "REFERENCE_ARTIFACT_FALLBACK";

    const endpointState: DemoEnvelope["endpointState"] = {
      decision: decisionApi.value
        ? decisionApi.state
        : { ...decisionApi.state, status: "FALLBACK" },
      referenceCase: referenceApi.value
        ? referenceApi.state
        : { ...referenceApi.state, status: "FALLBACK" },
      forecast: forecastApi.state,
      historicalReplay: replayApi.state,
    };

    const envelope: DemoEnvelope = {
      schemaVersion: "1.0",
      dataMode,
      retrievedAt: new Date().toISOString(),
      decision,
      decisionInput,
      referenceCase,
      forecast: forecastApi.value,
      replay: replayApi.value,
      forecastEvaluation,
      shockPresets,
      endpointState,
    };
    return NextResponse.json(envelope, {
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json(
      {
        error: "Governed reference artifacts are unavailable.",
        recovery: "Verify the repository data/reference checkout, then retry.",
      },
      { status: 503 },
    );
  }
}
