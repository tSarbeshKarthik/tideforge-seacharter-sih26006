import { createElement as h } from "react";

/** Display server-selected mode only. No browser flag, raw inputs or private metrics. */
export function InternalMlPanel({ decision }) {
  const metadata = decision?.forecast_serving;
  if (
    metadata?.serving_mode !== "INTERNAL_ENABLED" ||
    metadata.internal_only !== true
  ) return null;
  if (metadata.requested_model === "v8") return V8PointPanel({ metadata });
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

/** Keep the existing v6.4 and default views unchanged; no browser model selector. */
function V8PointPanel({ metadata }) {
  const selected = metadata.serving_status === "INTERNAL_V8_EXTENDED_HISTORY_POINT";
  const v64 = metadata.serving_status === "V8_INTERNAL_FALLBACK_TO_V64";
  const baseline = metadata.serving_status === "V8_INTERNAL_FALLBACK_TO_BASELINE";
  if (!selected && !v64 && !baseline) return null;
  return h("section", { className: "panel replay-panel", "aria-label": "Internal ML serving mode" },
    h("div", { className: "panel-heading" },
      h("div", null,
        h("span", { className: "eyebrow" }, "INTERNAL ML"),
        h("h2", null, selected ? "Panamax H10 v8" : "Panamax H10 v8 unavailable")),
      h("span", { className: "source-badge research" }, metadata.serving_status)),
    h("p", null, selected
      ? "Extended-history point model · Random Forest"
      : v64
        ? "Fallback: frozen Panamax H10 v6.4 ensemble selected. Archived input ends 2019-07-31."
        : "Fallback: baseline path retained. No v8 point forecast was served."),
    h("p", { className: "integrity-note" },
      "INTERNAL ONLY · USAGE_RIGHTS_UNRESOLVED · Official status remains BASELINE_WINNER."),
    selected ? h("p", { className: "integrity-note" },
      "ARCHIVED MARKET CONTEXT · EXTENDED-HISTORY INTERNAL MODEL. Archived observations through 2025-03-20; not current-market data.") : null,
    selected ? h("p", { className: "integrity-note" },
      "Point forecast: Reproduced (approximate agreement). Probabilistic intervals: Not enabled; calibration did not reproduce.") : null,
    selected ? h("p", { className: "integrity-note" },
      "Evaluation: RETROSPECTIVE_LOCKBOX_NOT_PRISTINE. H10 means ten published observations, not calendar days. The latest observation follows a 14-calendar-day gap.") : null,
    selected ? h("p", { className: "integrity-note" },
      "HSI / SI / PI / CI → 28 features → PI point forecast → governed freight regime adapter → existing decision engine. No PI-to-USD/MT conversion or v8 intervals enter Monte Carlo.") : null,
    selected && metadata.prediction_clipped ? h("p", { className: "integrity-note", role: "status" },
      `V8_POINT_PREDICTION_CLIPPED · Raw log-return ${metadata.raw_prediction}; served ${metadata.served_prediction}; training envelope ±${metadata.training_envelope}.`) : null,
    h("small", null,
      "No production promotion, source endorsement or probabilistic capability is implied."));
}
