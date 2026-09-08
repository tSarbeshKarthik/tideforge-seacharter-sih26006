import { createElement as h } from "react";

const record = value => value && typeof value === "object" && !Array.isArray(value) ? value : {};
const finite = value => typeof value === "number" && Number.isFinite(value) ? value : null;
const display = (value, digits = 0) => {
  const parsed = typeof value === "string" && value.trim() ? Number(value) : value;
  return finite(parsed) === null ? "Not supplied"
    : parsed.toLocaleString("en-US", { maximumFractionDigits: digits });
};
const label = value => typeof value === "string" && value.length ? value : "Not supplied";

export const ROUTE_RATE_STATUS = "Route-rate forecast: awaiting fixture-rate target data";
export const RATE_DISTINCTION = "Direct PI → USD/MT conversion: prohibited";
export const PRODUCTION_FEATURES = [
  "Historical route fixture rate", "Panamax market index/state", "Origin", "Destination",
  "Vessel class", "Cargo quantity", "Route distance", "Bunker/fuel price", "Laycan / timing",
  "Port congestion", "Vessel availability", "Seasonality", "Enterprise procurement history",
];

/** Presentation only. No forecasting, conversions, model selection or interval generation. */
export function freightOutlook(data) {
  const decision = record(data?.decision);
  const metadata = record(decision.forecast_serving);
  const signal = record(decision.market_regime_signal);
  const forecast = record(data?.forecast);
  const request = record(forecast.request);
  const distribution = record(forecast.distribution);
  const v64 = metadata.model_id === "PANAMAX_PI_H10_V6_4_FROZEN";
  const v8 = metadata.model_id === "PANAMAX_PI_H10_V8_EXTENDED_POINT";
  const internal = metadata.serving_mode === "INTERNAL_ENABLED" && metadata.internal_only === true;
  const base = { routeRate: null, routeRateStatus: ROUTE_RATE_STATUS, quantiles: [], point: null,
    fallback: label(metadata.fallback_status), warnings: [], asOf: "Not supplied", horizon: null };
  if (internal && (v64 || v8)) {
    const valid = signal.model_id === metadata.model_id && signal.target_semantics === "PI_LOG_RETURN"
      && signal.horizon_published_sessions === 10 && signal.unit === "DIMENSIONLESS_LOG_RETURN"
      && signal.route_rate_conversion_permitted === false;
    return { ...base, mode: v8 ? "v8" : "v64",
      name: v8 ? "Extended-history Panamax H10 point model" : "Frozen-before-evaluation Panamax H10 market model",
      status: label(metadata.serving_status), unit: "PI H10 log-return · dimensionless",
      horizon: valid ? 10 : null, asOf: valid ? label(signal.as_of) : "Not supplied",
      point: valid ? finite(signal.predicted_log_return) : null,
      uncertainty: v8 ? "Point forecast only. v8 probabilistic intervals are not enabled; calibration did not reproduce."
        : "Point market signal. This serving path supplies no calibrated forecast quantiles.",
      inputs: "28 end-of-session features from HSI, SI, PI and CI: lagged returns, PI volatility, cross-index spreads and seasonality. No route, fuel or AIS feed enters these frozen H10 models.",
      warnings: ["INTERNAL ONLY · USAGE_RIGHTS_UNRESOLVED · Archived market context, not live conditions.",
        ...(Array.isArray(metadata.warnings) ? metadata.warnings.filter(v => typeof v === "string") : [])],
    };
  }
  const valid = forecast.status === "AVAILABLE" && request.target_series_id === "PI" && request.target_unit === "INDEX_POINTS"
    && request.target_measure === "MARKET_INDEX" && request.route_id === null
    && distribution.unit === "INDEX_POINTS" && forecast.route_rate_conversion_permitted === false;
  return { ...base, mode: "baseline", name: "Governed Panamax index forecast · official baseline layer",
    status: valid ? label(forecast.promotion_status) : "FORECAST_UNAVAILABLE",
    unit: "Panamax Index points", horizon: valid ? finite(request.horizon_observations) : null,
    asOf: valid ? label(request.as_of) : "Not supplied",
    quantiles: valid ? ["p10", "p25", "p50", "p75", "p90"].map(key => ({ key, value: finite(distribution[key]) })) : [],
    uncertainty: "Research index quantiles only when returned by the governed API. They are not route-rate intervals or current-market evidence.",
    inputs: "Historical Panamax Index observations. The governed persistence baseline retained the official promotion decision; the H14 research contract is separate from H10 internal returns.",
    warnings: ["RESEARCH_EVALUATION_ONLY · BASELINE_WINNER is unchanged. A connected API does not mean live market data.",
      ...(internal ? [label(metadata.serving_status), label(metadata.fallback_reason)] : [])],
  };
}

const note = text => h("p", { className: "integrity-note" }, text);
const cell = (title, value) => h("div", { key: title }, h("span", null, title), h("b", null, value));

export function MarketRateDistinction() {
  return h("section", { className: "panel replay-panel", "aria-label": "Market forecast vs route freight rate" },
    h("div", { className: "panel-heading" }, h("div", null,
      h("span", { className: "eyebrow" }, "Forecast quantity boundary"),
      h("h2", null, "Market forecast vs route freight rate"))),
    h("p", null, "Panamax Index forecast: market/index signal. Route freight-rate forecast: commercial USD/MT target requiring historical fixture data."),
    note(RATE_DISTINCTION),
    note("IMPLIED VOYAGE ECONOMIC COST is not FORECAST FREIGHT RATE. Dividing voyage cost by cargo, applying a markup or multiplying PI by a coefficient does not create a supervised rate forecast."));
}

export function FreightForecastContent({ data }) {
  const outlook = freightOutlook(data);
  const reference = record(data.referenceCase);
  const economics = record(reference.economics_result);
  return h("div", null,
    h("section", { className: "panel replay-panel", "aria-label": "Freight-rate target and readiness" },
      h("div", { className: "panel-heading" }, h("div", null,
        h("span", { className: "eyebrow" }, "Production forecast target"),
        h("h2", null, "Route-specific freight rate — USD/MT")),
      h("span", { className: "source-badge unknown" }, "Route-rate target data not supplied")),
      h("p", { role: "status" }, outlook.routeRateStatus),
      h("div", { className: "replay-grid" },
        cell("Route context · TF-RC01", "Hay Point / DBCT → Paradip"),
        cell("Vessel class", label(record(reference.vessel).size_class)),
        cell("Voyage basis · scenario assumption", `${display(economics.delivered_tonnage_mt)} MT`)),
      note("The current research model forecasts Panamax market movement. A production route-rate model would use historical fixture rates as the supervised target. The market model itself is not route-specific.")),
    h("section", { className: "panel replay-panel", "aria-label": "Current freight-market forecasting layer" },
      h("div", { className: "panel-heading" }, h("div", null,
        h("span", { className: "eyebrow" }, "Current freight-market forecasting layer"),
        h("h2", null, outlook.name)), h("span", { className: "source-badge research" }, outlook.status)),
      h("div", { className: "replay-grid" },
        cell("Quantity", outlook.unit),
        cell("Horizon", outlook.horizon === null ? "Not supplied" : `${outlook.horizon} published observations`),
        cell("Historical as-of", outlook.asOf),
        ...(outlook.mode !== "baseline" ? [cell("Served point", display(outlook.point, 8))] : [])),
      outlook.quantiles.length ? h("div", { className: "forecast-values", "aria-label": "Research Panamax quantiles in index points" },
        ...outlook.quantiles.map(q => cell(q.key.toUpperCase(), display(q.value, 2)))) : null,
      note(outlook.inputs), note(outlook.uncertainty),
      !outlook.quantiles.length && outlook.point === null ? note("No forecast value available from this serving path. The UI does not synthesize one.") : null,
      ...outlook.warnings.map((warning, i) => h("p", { className: "integrity-note", key: i }, warning)),
      note("Forecast uncertainty describes the market prediction. Monte Carlo cost/risk distributions and War Room shocks are separately labelled scenario assumptions—not inferred model confidence.")),
    h(MarketRateDistinction),
    h("section", { className: "panel replay-panel", "aria-label": "Production route-rate architecture — proposed, not live" },
      h("div", { className: "panel-heading" }, h("div", null,
        h("span", { className: "eyebrow" }, "Production pathway · proposed, not live"),
        h("h2", null, "From fixture history to route freight rates"))),
      h("p", null, "Supervised target: historical route fixture rates in USD/MT. Panamax ML is a market feature/signal, not the target and not a conversion factor."),
      h("div", { className: "source-grid" },
        h("article", null, h("h3", null, "Target and candidate inputs"),
          h("ul", null, ...PRODUCTION_FEATURES.map(item => h("li", { key: item }, item)))),
        h("article", null, h("h3", null, "Governed predictive pipeline"),
          h("ol", null,
            h("li", null, "Rights-cleared fixture targets + historical market, route, vessel and cost signals."),
            h("li", null, "Point-in-time features → supervised route-rate forecast → evaluated uncertainty distribution."),
            h("li", null, "Scenario simulation → charter strategy → FIX / WAIT / PARTIAL FIX → procurement impact.")),
          h("p", null, "Historical SAIL / enterprise charter fixtures, licensed market data, bunker data and port / vessel / AIS inputs would support this pathway. These feeds are not represented as installed or live."))),
      note("Before production: resolve rights and target comparability; validate chronological/walk-forward performance against baselines and calibrate uncertainty. Route distances remain analytical approximations. No new training or forecast claims accompany this architecture.")),
    h("section", { className: "panel replay-panel", "aria-label": "Preserved market-model modes" },
      h("h2", null, "Market models within a larger freight forecasting system"),
      h("div", { className: "source-grid" },
        h("article", null, h("h3", null, "BASELINE_WINNER"), h("p", null, "Official governed H14 Panamax index layer. Persistence remained stronger on the untouched chronological test.")),
        h("article", null, h("h3", null, "v6.4"), h("p", null, "Frozen-before-evaluation Panamax H10 market model. Preserved internal serving and fallback role.")),
        h("article", null, h("h3", null, "v8"), h("p", null, "Extended-history Panamax H10 point model. Archived through March 2025; retrospective lockbox, not pristine. Probabilistic intervals disabled."))),
      note("The internal models remain rights-unresolved market intelligence. Either could become a feature in a future rights-cleared route-rate predictor; neither is a route-rate model today.")));
}
