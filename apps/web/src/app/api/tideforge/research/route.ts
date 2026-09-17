import { readReferenceJson } from "@/lib/server-data";
export async function GET() {
  try {
    return Response.json(
      await readReferenceJson(
        "data/reference/freight/evaluations/panamax_pi_h14_future_index_level.json",
      ),
    );
  } catch {
    return Response.json(
      { reason: "ARCHIVED_RESEARCH_UNAVAILABLE" },
      { status: 503 },
    );
  }
}
