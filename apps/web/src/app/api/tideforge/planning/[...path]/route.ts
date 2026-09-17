import { NextRequest } from "next/server";

const routes: Record<string, { path: string; method: string }> = {
  sources: { path: "/v1/product/sources", method: "GET" },
  readiness: { path: "/v1/product/readiness", method: "POST" },
  plan: { path: "/v1/planning/procurement-plan", method: "POST" },
  commit: { path: "/v1/planning/commit", method: "POST" },
  scenarios: { path: "/v1/planning/scenario-analysis", method: "POST" },
  records: { path: "/v1/planning/records", method: "GET" },
};
async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  const route = routes[path[0]];
  if (
    !route ||
    request.method !== route.method ||
    path.length > 2 ||
    (path.length === 2 &&
      (path[0] !== "records" || !/^[a-zA-Z0-9_-]{1,128}$/.test(path[1])))
  ) {
    return Response.json({ reason: "UNKNOWN_OPERATION" }, { status: 404 });
  }
  const origin = request.headers.get("origin");
  if (request.method === "POST" && origin) {
    let accepted = false;
    try {
      accepted = process.env.TIDEFORGE_WEB_ORIGIN
        ? origin === process.env.TIDEFORGE_WEB_ORIGIN
        : new URL(origin).host === request.headers.get("host");
    } catch {
      accepted = false;
    }
    if (!accepted)
      return Response.json({ reason: "ORIGIN_REJECTED" }, { status: 403 });
  }
  try {
    let body: string | undefined;
    if (request.method === "POST") {
      const reader = request.body?.getReader();
      const chunks: Uint8Array[] = [];
      let size = 0;
      if (reader) {
        let expired = false;
        const timer = setTimeout(() => {
          expired = true;
          void reader.cancel();
        }, 10_000);
        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            size += value.length;
            if (size > 1_048_576) {
              await reader.cancel();
              return Response.json(
                { reason: "LIMIT_EXCEEDED" },
                { status: 413 },
              );
            }
            chunks.push(value);
          }
          if (expired)
            return Response.json({ reason: "TIMEOUT" }, { status: 408 });
        } finally {
          clearTimeout(timer);
        }
      }
      body = Buffer.concat(chunks).toString("utf8");
      JSON.parse(body);
    }
    const key = process.env.TIDEFORGE_API_KEY;
    const response = await fetch(
      `${process.env.TIDEFORGE_INTELLIGENCE_API_URL ?? "http://127.0.0.1:8000"}${route.path}${path[1] ? `/${path[1]}` : ""}`,
      {
        method: request.method,
        body,
        cache: "no-store",
        headers: {
          "content-type": "application/json",
          ...(key ? { "x-tideforge-key": key } : {}),
        },
        signal: AbortSignal.timeout(130_000),
      },
    );
    if (!response.ok) {
      // Only typed field locations are forwarded; never raw validation inputs or contexts.
      const errors =
        response.status === 422
          ? await response.json().catch(() => null)
          : null;
      const fields = Array.isArray(errors?.detail)
        ? errors.detail
            .slice(0, 50)
            .map((e: { loc?: unknown }) =>
              Array.isArray(e.loc)
                ? e.loc
                    .filter(
                      (x: unknown) =>
                        typeof x === "string" || typeof x === "number",
                    )
                    .join(".")
                : "input",
            )
        : [];
      // Do not forward server traceback, validation inputs or private source paths.
      return Response.json(
        {
          reason:
            response.status === 422
              ? "INPUT_REQUIRED"
              : response.status === 503 && path[0] === "commit"
                ? "COMMIT_UNAVAILABLE_NOT_DURABLE"
                : response.status === 429
                  ? "BUSY_RETRY"
                  : "SERVICE_UNAVAILABLE",
          status: response.status,
          fields,
        },
        { status: response.status },
      );
    }
    return Response.json(await response.json(), {
      headers: { "Cache-Control": "no-store" },
    });
  } catch (error) {
    return Response.json(
      {
        reason:
          error instanceof SyntaxError
            ? "INVALID_JSON"
            : "SERVICE_UNAVAILABLE_OR_TIMEOUT",
      },
      { status: error instanceof SyntaxError ? 400 : 503 },
    );
  }
}
export const GET = proxy;
export const POST = proxy;
