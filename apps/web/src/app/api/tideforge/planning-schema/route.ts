export async function GET() {
  try {
    const key = process.env.TIDEFORGE_API_KEY;
    const r = await fetch(
      `${process.env.TIDEFORGE_INTELLIGENCE_API_URL ?? "http://127.0.0.1:8000"}/v1/product/schema`,
      {
        cache: "no-store",
        signal: AbortSignal.timeout(5000),
        headers: key ? { "x-tideforge-key": key } : {},
      },
    );
    if (!r.ok) throw new Error();
    return Response.json(await r.json());
  } catch {
    return Response.json(
      { reason: "SCHEMA_SERVICE_UNAVAILABLE" },
      { status: 503 },
    );
  }
}
