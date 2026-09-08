import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { FreightForecastContent, freightOutlook, PRODUCTION_FEATURES,
  ROUTE_RATE_STATUS, RATE_DISTINCTION } from "../src/components/freight-forecast-content.mjs";

const read = path => readFile(new URL(path, import.meta.url), "utf8");
const root = new URL("../../../", import.meta.url);
const referenceCase = JSON.parse(await readFile(new URL("data/reference/scenarios/tf-rc01-base-v1-result.json", root), "utf8"));
const render = data => renderToStaticMarkup(createElement(FreightForecastContent, { data }));
const base = { referenceCase, decision: {}, forecast: null };
// SYNTHETIC payloads test presentation only. They are not model evidence.
const research = { status: "AVAILABLE", promotion_status: "BASELINE_WINNER",
  route_rate_conversion_permitted: false,
  request: { target_series_id: "PI", target_measure: "MARKET_INDEX", target_unit: "INDEX_POINTS",
    route_id: null, horizon_observations: 14, as_of: "2019-07-11T00:00:00Z" },
  distribution: { unit: "INDEX_POINTS", p10: 101, p25: 102, p50: 103, p75: 104, p90: 105 } };
const internal = mode => {
  const model_id = mode === "v8" ? "PANAMAX_PI_H10_V8_EXTENDED_POINT" : "PANAMAX_PI_H10_V6_4_FROZEN";
  return { forecast_serving: { model_id, serving_mode: "INTERNAL_ENABLED", internal_only: true,
    serving_status: mode === "v8" ? "INTERNAL_V8_EXTENDED_HISTORY_POINT" : "INTERNAL_ML_WINNER", warnings: [] },
  market_regime_signal: { model_id, target_semantics: "PI_LOG_RETURN", horizon_published_sessions: 10,
    unit: "DIMENSIONLESS_LOG_RETURN", route_rate_conversion_permitted: false,
    predicted_log_return: -0.12, as_of: mode === "v8" ? "2025-03-20T23:59:59Z" : "2019-07-31T23:59:59Z" } };
};

test("new Freight Forecast route precedes existing routes without removing them", async () => {
  const shell = await read("../src/components/app-shell.tsx");
  const actual = [...shell.matchAll(/href: "(\/[^\"]+)", label: "([^\"]+)", code: "(\d+)"/g)].map(m => [m[1], m[2], m[3]]);
  assert.deepEqual(actual, [
    ["/freight-forecast", "Freight Forecast", "01"], ["/mission-control", "Mission Control", "02"],
    ["/decision", "Charter Decision", "03"], ["/war-room", "War Room", "04"],
    ["/intelligence", "Intelligence", "05"], ["/impact", "India Impact", "06"],
  ]);
  for (const [route] of actual) {
    assert.match(await read(`../src/app/(operations)${route}/page.tsx`), /export default function/);
  }
  assert.match(await read("../src/app/(operations)/freight-forecast/page.tsx"), /return <FreightForecast \/>/);
});

test("route-rate surface gives target basis and absence, never an invented rate", () => {
  const html = render(base);
  for (const text of [ROUTE_RATE_STATUS, "Route-specific freight rate — USD/MT",
    "Route-rate target data not supplied", "Hay Point / DBCT → Paradip", "PANAMAX", "75,000 MT",
    "supervised target", RATE_DISTINCTION]) assert.ok(html.includes(text), text);
  assert.equal(freightOutlook(base).routeRate, null);
  assert.doesNotMatch(html, /\$\s*\d|952[,.]66|12\.70|450,000/);
});

test("prototype keeps the research H14 index quantiles in their actual unit", () => {
  const data = { ...base, forecast: research };
  const outlook = freightOutlook(data);
  assert.equal(outlook.horizon, 14);
  assert.equal(outlook.unit, "Panamax Index points");
  assert.equal(outlook.status, "BASELINE_WINNER");
  assert.equal(outlook.point, null);
  assert.deepEqual(outlook.quantiles.map(q => q.value), [101, 102, 103, 104, 105]);
  assert.match(render(data), /RESEARCH_EVALUATION_ONLY/);
});

for (const mode of ["v64", "v8"]) {
  test(`${mode} is a point H10 market signal; never borrows the H14 distribution`, () => {
    const data = { ...base, decision: internal(mode), forecast: research };
    const before = JSON.stringify(data);
    const outlook = freightOutlook(data);
    assert.equal(outlook.mode, mode);
    assert.equal(outlook.horizon, 10);
    assert.equal(outlook.point, -0.12);
    assert.deepEqual(outlook.quantiles, []);
    assert.equal(outlook.routeRate, null);
    assert.match(render(data), /USAGE_RIGHTS_UNRESOLVED/);
    assert.doesNotMatch(render(data), /Research Panamax quantiles in index points/);
    assert.equal(JSON.stringify(data), before);
  });
}

test("v8 explicitly disclaims reproduced calibration and live market evidence", () => {
  const html = render({ ...base, decision: internal("v8") });
  assert.match(html, /v8 probabilistic intervals are not enabled; calibration did not reproduce/);
  assert.match(html, /Archived market context, not live conditions/);
  assert.match(html, /retrospective lockbox, not pristine/);
});

for (const field of ["model_id", "unit", "horizon_published_sessions", "route_rate_conversion_permitted"]) {
  test(`invalid internal signal ${field} fails closed without manufacturing a forecast`, () => {
    const decision = internal("v8");
    decision.market_regime_signal[field] = "invalid";
    const outlook = freightOutlook({ ...base, decision, forecast: research });
    assert.equal(outlook.point, null);
    assert.deepEqual(outlook.quantiles, []);
    assert.equal(outlook.routeRate, null);
  });
}

for (const value of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY]) {
  test(`missing or nonfinite internal prediction ${String(value)} stays unavailable`, () => {
    const decision = internal("v8");
    decision.market_regime_signal.predicted_log_return = value;
    assert.equal(freightOutlook({ ...base, decision }).point, null);
    assert.match(render({ ...base, decision }), /No forecast value available/);
  });
}

test("legitimate zero point is retained, not substituted for missing data", () => {
  const decision = internal("v64");
  decision.market_regime_signal.predicted_log_return = 0;
  assert.equal(freightOutlook({ ...base, decision }).point, 0);
});

test("absent or unavailable forecast cannot render an old supplied distribution", () => {
  assert.deepEqual(freightOutlook(base).quantiles, []);
  assert.deepEqual(freightOutlook({ ...base, forecast: { ...research, status: "UNAVAILABLE" } }).quantiles, []);
  assert.match(render(base), /FORECAST_UNAVAILABLE/);
});

test("v8 fallback labels the actually served v6.4 model", () => {
  const decision = internal("v64");
  decision.forecast_serving.requested_model = "v8";
  decision.forecast_serving.serving_status = "V8_INTERNAL_FALLBACK_TO_V64";
  assert.equal(freightOutlook({ ...base, decision }).mode, "v64");
  assert.match(render({ ...base, decision }), /V8_INTERNAL_FALLBACK_TO_V64/);
});

test("v8 baseline fallback does not claim v8 inference or attach its intervals", () => {
  const decision = { forecast_serving: { serving_mode: "INTERNAL_ENABLED", internal_only: true,
    model_id: "gradient-boosting-panamax-pi-h14", serving_status: "V8_INTERNAL_FALLBACK_TO_BASELINE" } };
  const outlook = freightOutlook({ ...base, decision, forecast: research });
  assert.equal(outlook.mode, "baseline");
  assert.equal(outlook.horizon, 14);
  assert.match(render({ ...base, decision, forecast: research }), /V8_INTERNAL_FALLBACK_TO_BASELINE/);
});

test("production architecture distinguishes target from candidate features and future feeds", () => {
  const html = render(base);
  assert.equal(PRODUCTION_FEATURES.length, 13);
  for (const feature of PRODUCTION_FEATURES) assert.ok(html.includes(feature), feature);
  assert.match(html, /proposed, not live/);
  assert.match(html, /Panamax ML is a market feature\/signal, not the target/);
  assert.match(html, /not represented as installed or live/);
  assert.match(html, /chronological\/walk-forward/);
});

test("Mission Control and downstream introductions lead with freight outlook", async () => {
  const views = await read("../src/components/demo-views.tsx");
  const mission = views.slice(views.indexOf("export function MissionControl"), views.indexOf("function StrategyTable"));
  assert.ok(mission.indexOf("Freight outlook") < mission.indexOf("<DecisionHero"));
  assert.match(mission, /Freight outlook → Physical feasibility → Voyage economics → Risk simulation → Charter recommendation/);
  assert.match(views, /optimizer consumes the governed freight outlook rather than replacing the forecasting problem/);
  assert.match(views, /Hypothetical shocks are assumptions, not forecasts/);
  assert.match(views, /IMPLIED VOYAGE ECONOMIC COST is not FORECAST FREIGHT RATE/);
  assert.match(views, /better charter timing → reduced freight exposure → stronger procurement continuity/);
});

test("native visual system and copy-only landing retain frozen CSS, motion and artwork", async () => {
  const pins = [
    ["apps/web/src/components/landing/landing.module.css", "95fcaf48d7c9cf903b4c5c84393efa982b267a81c6f7ba1cce7377ca61ef0fa3"],
    ["apps/web/src/components/operations.module.css", "7680cc0ac9b834baf76e04db58b9b384ab1de7b0101722a231c256179faa552c"],
  ];
  for (const [path, digest] of pins) {
    const bytes = (await readFile(new URL(path, root), "utf8")).replace(/\r\n/g, "\n");
    assert.equal(createHash("sha256").update(bytes).digest("hex"), digest);
  }
  const source = await read("../src/components/freight-forecast-content.mjs");
  assert.doesNotMatch(source, /style:|fetch\(|Math\.exp|\.fit\(|predict\(|process\.env/);
});
