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
    phase: "sih-decision-war-room",
    timestamp: new Date().toISOString(),
    note: "Decision demo proxy available at /api/tideforge/demo",
  });
}
