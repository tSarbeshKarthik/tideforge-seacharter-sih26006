import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { InternalMlPanel } from "../src/components/internal-ml-panel.mjs";

function render(metadata) {
  return renderToStaticMarkup(createElement(InternalMlPanel, {
    decision: metadata ? { forecast_serving: metadata } : {},
  }));
}
const ENABLED = {
  serving_mode: "INTERNAL_ENABLED", internal_only: true,
  serving_status: "INTERNAL_ML_WINNER",
};

test("default Intelligence UI gains no rendered element", () => {
  assert.equal(render(null), "");
  assert.equal(render({ serving_mode: "OFFICIAL_DEFAULT", internal_only: false }), "");
});

test("internal panel requires explicit server-side enabled metadata", () => {
  assert.equal(render({ ...ENABLED, internal_only: false }), "");
  assert.equal(render({ ...ENABLED, serving_mode: "OFFICIAL_DEFAULT" }), "");
  assert.equal(render({ ...ENABLED, serving_status: "UNKNOWN" }), "");
});

test("internal panel renders bounded factual flow and archived-context warning", () => {
  const html = render(ENABLED);
  assert.match(html, /INTERNAL ML/);
  assert.match(html, /Panamax H10 Ensemble/);
  assert.match(html, /Frozen Panamax ensemble selected for internal evaluation mode/);
  assert.match(html, /28 point-in-time features/);
  assert.match(html, /not current-market data/);
  assert.match(html, /USAGE_RIGHTS_UNRESOLVED/);
  assert.match(html, /Official status remains BASELINE_WINNER/);
});

test("internal fallback never presents successful ML selection", () => {
  const html = render({ ...ENABLED, serving_status: "ML_INTERNAL_FALLBACK_TO_BASELINE" });
  assert.match(html, /Baseline path retained/);
  assert.doesNotMatch(html, /Frozen Panamax ensemble selected/);
});

test("internal panel publishes neither private metrics nor browser environment flags", async () => {
  const source = await readFile("src/components/internal-ml-panel.mjs", "utf8");
  assert.doesNotMatch(source, /process\.env|NEXT_PUBLIC_|private_validation|8\.96|62\.69|1257/);
  const views = await readFile("src/components/demo-views.tsx", "utf8");
  assert.equal(views.match(/<InternalMlPanel /g)?.length, 1);
  assert.match(views, /<InternalMlPanel decision=\{data.decision\}/);
});

const V8 = {
  serving_mode: "INTERNAL_ENABLED", internal_only: true, requested_model: "v8",
  serving_status: "INTERNAL_V8_EXTENDED_HISTORY_POINT", prediction_clipped: false,
};

test("v8 panel discloses archived point-only scope and probabilistic discrepancy", () => {
  const html = render(V8);
  for (const label of ["Panamax H10 v8", "Extended-history point model", "Random Forest",
    "ARCHIVED MARKET CONTEXT", "EXTENDED-HISTORY INTERNAL MODEL", "2025-03-20",
    "Point forecast: Reproduced", "Probabilistic intervals: Not enabled",
    "calibration did not reproduce", "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE",
    "USAGE_RIGHTS_UNRESOLVED", "Official status remains BASELINE_WINNER"])
    assert.ok(html.includes(label), label);
  assert.doesNotMatch(html, /88\.72|84\.03|ML winner|Panamax H10 Ensemble/);
});

test("v8 fallback names actual v6.4 source without v8 success claims", () => {
  const html = render({ ...V8, serving_status: "V8_INTERNAL_FALLBACK_TO_V64" });
  assert.match(html, /v8 unavailable/);
  assert.match(html, /v6.4 ensemble selected/);
  assert.match(html, /2019-07-31/);
  assert.doesNotMatch(html, /Extended-history point model|Point forecast: Reproduced/);
});

test("v8 fallback baseline does not imply successful internal inference", () => {
  const html = render({ ...V8, serving_status: "V8_INTERNAL_FALLBACK_TO_BASELINE" });
  assert.match(html, /baseline path retained/);
  assert.match(html, /No v8 point forecast was served/);
  assert.doesNotMatch(html, /Random Forest|Point forecast: Reproduced/);
});

test("v8 clipped point discloses raw served and envelope values", () => {
  const html = render({ ...V8, prediction_clipped: true,
    raw_prediction: 1.2, served_prediction: 0.5, training_envelope: 0.5 });
  assert.match(html, /V8_POINT_PREDICTION_CLIPPED/);
  assert.match(html, /Raw log-return 1.2; served 0.5; training envelope ±0.5/);
  assert.match(html, /role="status"/);
  assert.doesNotMatch(render(V8), /V8_POINT_PREDICTION_CLIPPED/);
});

test("v8 panel still requires explicit internal backend provenance", () => {
  assert.equal(render({ ...V8, internal_only: false }), "");
  assert.equal(render({ ...V8, serving_mode: "OFFICIAL_DEFAULT" }), "");
  assert.equal(render({ ...V8, serving_status: "UNKNOWN" }), "");
});
