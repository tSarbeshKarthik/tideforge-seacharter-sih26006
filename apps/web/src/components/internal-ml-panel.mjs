import { createElement as h } from "react";

/** Display server-selected mode only. No browser flag, raw inputs or private metrics. */
export function InternalMlPanel({ decision }) {
  const metadata = decision?.forecast_serving;
  if (
    metadata?.serving_mode !== "INTERNAL_ENABLED" ||
    metadata.internal_only !== true
  ) return null;
  const selected = metadata.serving_status === "INTERNAL_ML_WINNER";
  const fallback = metadata.serving_status === "ML_INTERNAL_FALLBACK_TO_BASELINE";
  if (!selected && !fallback) return null;
  return h("section", { className: "panel replay-panel", "aria-label": "Internal ML serving mode" },
    h("div", { className: "panel-heading" },
      h("div", null,
        h("span", { className: "eyebrow" }, "INTERNAL ML"),
        h("h2", null, "Panamax H10 Ensemble")),
      h("span", { className: "source-badge research" }, metadata.serving_status)),
    h("p", null, selected
      ? "Frozen Panamax ensemble selected for internal evaluation mode."
      : "Internal ML unavailable. Baseline path retained; ML_INTERNAL_FALLBACK_TO_BASELINE."),
    h("p", { className: "integrity-note" },
      "INTERNAL ONLY · USAGE_RIGHTS_UNRESOLVED · Official status remains BASELINE_WINNER."),
    h("p", { className: "integrity-note" },
      "Archived input ending 2019-07-31 — not current-market data. H10 is a log-return signal, not USD/MT or a calibrated distribution."),
    selected ? h("p", { className: "integrity-note" },
      "Historical dry-bulk indices → 28 point-in-time features → Ridge + RF + Extra Trees + HistGradientBoosting → validation-weighted ensemble → H10 Panamax return forecast → freight regime signal → decision engine") : null,
    h("small", null,
      "No private performance metrics are published here. No source endorsement or production promotion is implied."));
}
