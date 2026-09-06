export type JsonRecord = Record<string, unknown>;

export interface EndpointState {
  status: "LIVE" | "FALLBACK" | "UNAVAILABLE";
  detail?: string;
}

export interface DemoEnvelope {
  schemaVersion: "1.0";
  dataMode: "LIVE_API" | "LIVE_API_PARTIAL" | "REFERENCE_ARTIFACT_FALLBACK";
  retrievedAt: string;
  decision: JsonRecord;
  decisionInput: JsonRecord;
  referenceCase: JsonRecord;
  forecast: JsonRecord | null;
  replay: JsonRecord | null;
  forecastEvaluation: JsonRecord;
  shockPresets: JsonRecord;
  endpointState: Record<string, EndpointState>;
}

export interface ShockEnvelope {
  schemaVersion: "1.0";
  dataMode: "LIVE_API";
  result: JsonRecord;
}
