import { NextResponse } from "next/server";

import { intelligenceFetch, readReferenceJson } from "@/lib/server-data";
import type { JsonRecord, ShockEnvelope } from "@/lib/demo-types";

function asRecord(value: unknown): JsonRecord {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonRecord)
    : {};
}

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const body = asRecord(await request.json());
    const shockType = typeof body.shockType === "string" ? body.shockType : "";
    const [baseRequest, presetArtifact] = await Promise.all([
      readReferenceJson("data/reference/scenarios/tf-rc01-decision-v1-input.json"),
      readReferenceJson("data/reference/decision/shock-presets-v1.json"),
    ]);
    const shocks = asRecord(presetArtifact.shocks);
    const selected = asRecord(shocks[shockType]);
    if (!shockType || Object.keys(selected).length === 0) {
      return NextResponse.json({ error: "Unknown governed shock preset." }, { status: 400 });
    }

    const result = await intelligenceFetch("/v1/decisions/charter/shock", {
      base_request: baseRequest,
      shock: {
        shock_type: shockType,
        changes: asRecord(selected.changes),
        classification: "SCENARIO_ASSUMPTION",
        description: selected.description,
      },
    });
    const envelope: ShockEnvelope = {
      schemaVersion: "1.0",
      dataMode: "LIVE_API",
      result,
    };
    return NextResponse.json(envelope, { headers: { "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json(
      {
        error: "Shock evaluation is unavailable.",
        recovery:
          "Start the TideForge intelligence API; shock outputs are never synthesized by the frontend.",
      },
      { status: 503 },
    );
  }
}
