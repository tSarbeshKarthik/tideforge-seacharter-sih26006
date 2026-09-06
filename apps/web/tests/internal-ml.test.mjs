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
