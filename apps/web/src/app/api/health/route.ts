import { NextResponse } from "next/server";

/**
 * GET /api/health
 *
 * Frontend health check endpoint.
 * Proxies to the intelligence service for backend status when available.
 */
export async function GET(): Promise<NextResponse> {
  return NextResponse.json({
    status: "ok",
    service: "tideforge-web",
    phase: "recovery-phase-a",
    timestamp: new Date().toISOString(),
    note: "Intelligence service at localhost:8000 — not proxied in this phase",
  });
}
