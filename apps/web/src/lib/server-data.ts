import "server-only";

import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

import type { JsonRecord } from "@/lib/demo-types";

const API_BASE = (
  process.env.TIDEFORGE_INTELLIGENCE_API_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

function repositoryFile(relativePath: string): string {
  const candidates = [
    resolve(/* turbopackIgnore: true */ process.cwd(), relativePath),
    resolve(/* turbopackIgnore: true */ process.cwd(), "../..", relativePath),
  ];
  const path = candidates.find((candidate) => existsSync(candidate));
  if (!path) throw new Error(`Reference artifact is unavailable: ${relativePath}`);
  return path;
}

export async function readReferenceJson(relativePath: string): Promise<JsonRecord> {
  const contents = await readFile(repositoryFile(relativePath), "utf8");
  return JSON.parse(contents) as JsonRecord;
}

export async function intelligenceFetch(
  pathname: string,
  body?: JsonRecord,
): Promise<JsonRecord> {
  const response = await fetch(`${API_BASE}${pathname}`, {
    method: body ? "POST" : "GET",
    body: body ? JSON.stringify(body) : undefined,
    headers: {
      ...(body ? { "content-type": "application/json" } : {}),
      ...(process.env.TIDEFORGE_API_KEY ? { "x-tideforge-key": process.env.TIDEFORGE_API_KEY } : {}),
    },
    cache: "no-store",
    signal: AbortSignal.timeout(4_000),
  });
  if (!response.ok) {
    throw new Error(`Intelligence API returned ${response.status} for ${pathname}`);
  }
  return (await response.json()) as JsonRecord;
}

export function cloneWithReplayDates(input: JsonRecord): JsonRecord {
  return {
    ...input,
    as_of: "2019-07-11T00:00:00Z",
    review_at: "2019-07-18T00:00:00Z",
    delivery_deadline: "2019-08-31T00:00:00Z",
    market_regime_signal: null,
  };
}
