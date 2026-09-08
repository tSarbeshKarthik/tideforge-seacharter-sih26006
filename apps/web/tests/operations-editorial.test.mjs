import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import postcss from "postcss";

const read = (file) => readFile(new URL(file, import.meta.url), "utf8");
const [css, shell, views, layout, landing] = await Promise.all([
  read("../src/components/operations.module.css"),
  read("../src/components/app-shell.tsx"),
  read("../src/components/demo-views.tsx"),
  read("../src/app/layout.tsx"),
  read("../src/app/page.tsx"),
]);
const rules = postcss.parse(css);

test("operational editorial CSS is scoped even after client navigation back to landing", () => {
  rules.walkRules((rule) => {
    for (const selector of rule.selectors) assert.ok(selector.startsWith(".interface"), selector);
  });
  assert.match(shell, /app-frame \$\{styles.interface\} \$\{operationsSans.variable\}/);
  assert.doesNotMatch(layout + landing, /operationsSans|operations\.module/);
});

test("operations reuse the pinned self-hosted variable font without runtime font services", () => {
  assert.match(shell, /src: "\.\/landing\/fonts\/SourceSans3VF-Upright\.woff2"/);
  assert.match(shell, /weight: "200 900"/);
  assert.match(css, /font-variant-numeric: tabular-nums/);
  assert.doesNotMatch(css, /https?:|@import|@keyframes|backdrop-filter/);
  assert.match(css, /\.machine-id, \.fingerprint/);
  assert.match(css, /td:first-child b[^}]+var\(--operations-code\)/);
});

test("ranked strategies retain semantic columns and keyboard-accessible horizontal scrolling", () => {
  assert.match(views, /className="table-wrap" role="region" aria-label="Ranked strategies[^"\n]+" tabIndex=\{0\}/);
  assert.match(views, /<table aria-label="Ranked charter strategies">/);
  assert.equal((views.match(/<th scope="col">/g) ?? []).length, 7);
  assert.match(css, /td:first-child\) \{ display: table-cell/);
  assert.match(views, /<em>SELECTED<\/em>/);
});

test("scenario selection and comparison communicate state without relying only on color", () => {
  assert.match(views, /aria-pressed=\{selectedShock === shockType\}/);
  assert.equal((views.match(/role="columnheader"/g) ?? []).length, 4);
  assert.match(views, /role="rowheader">\{label\}/);
  assert.equal((views.match(/role="cell"/g) ?? []).length, 3);
  assert.match(views, /DECISION CHANGED/);
  assert.match(views, /DECISION RETAINED/);
  assert.match(views, /HYPOTHETICAL STRESS\/OPPORTUNITY SCENARIO/);
});

test("mobile navigation keeps names, API status and explicit focus treatments", () => {
  assert.match(shell, /className="nav-label">\{item.label\}/);
  assert.match(shell, /aria-current=\{active \? "page" : undefined\}/);
  assert.match(shell, /aria-expanded=\{drawerOpen\}/);
  assert.match(css, /\.connection-badge\) \{ display: inline-flex/);
  assert.match(css, /\[tabindex\]\):focus-visible\)[^}]+outline: 2px solid var\(--accent-strong\)/);
  assert.doesNotMatch(css, /overflow-x:\s*hidden|outline:\s*(?:0|none)/);
});

test("research and impact limitations remain readable, explicit and unhidden", () => {
  assert.match(views, />BASELINE WINNER<\/div>/);
  assert.match(views, /<InternalMlPanel decision=\{data.decision\}/);
  assert.match(views, /Scenario-estimated comparison/);
  assert.match(views, /Verified realized savings/);
  assert.match(views, /impact.verified_realized_savings === false \? "NO" : "UNKNOWN"/);
  assert.match(css, /\.impact-verification\) \{[^}]+background: var\(--warning-soft\)/);
  assert.match(css, /\.integrity-note\)[^}]+font-size: 12px/);
});

test("severe-weather scenario label and subtitle are explicit in selection and output", () => {
  assert.match(views, /CYCLONE_DISRUPTION: "Severe weather disruption"/);
  assert.doesNotMatch(views, /Cyclone disruption/i);
  assert.match(views, /Hypothetical stress scenario — not a weather forecast\./);
  assert.match(views, /shockType === "CYCLONE_DISRUPTION" \? WEATHER_SCENARIO_NOTE/);
  assert.match(views, /selectedShock === "CYCLONE_DISRUPTION" \? `\$\{WEATHER_SCENARIO_NOTE\} \$\{WEATHER_SCENARIO_DESCRIPTION\}`/);
  assert.match(views, /onClick=\{\(\) => runShock\(shockType\)\}/);
});

test("weather copy describes a manual operational shock, not an installed prediction feed", () => {
  for (const copy of ["TideForge does not forecast weather or cyclones.",
    "manually applies a hypothetical operational shock", "stress-test the existing charter recommendation",
    "delay, waiting and productivity assumptions", "authoritative external weather forecast",
    "no such live feed exists in the current prototype"])
    assert.ok(views.includes(copy), copy);
});
