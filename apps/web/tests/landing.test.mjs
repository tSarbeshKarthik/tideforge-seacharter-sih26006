import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import test from "node:test";
import ts from "typescript";

const read = path => readFile(new URL(path, import.meta.url), "utf8");
const page = await read("../src/app/page.tsx");
const landing = await read("../src/components/landing/landing-page.tsx");
const visual = await read("../src/components/landing/hero-visual.tsx");
const scene = await read("../src/components/landing/hero-scene.ts");
const css = await read("../src/components/landing/landing.module.css");

test("home renders the TideForge landing experience without the operational data provider", async () => {
  assert.match(page, /return <LandingPage \/>/);
  const layout = await read("../src/app/layout.tsx");
  assert.doesNotMatch(layout, /DemoProvider|AppShell/);
  assert.match(landing, /alt="TideForge"/);
  assert.match(landing, /SMART INDIA HACKATHON 2026/);
});

test("landing contains the requested headline and direct command-center CTAs", () => {
  assert.match(landing, /See the freight market <span>before you charter\.<\/span>/);
  assert.match(landing, /ML-powered Panamax freight intelligence, uncertainty simulation/);
  assert.match(landing, /href="\/mission-control"[^>]+>ENTER COMMAND CENTER/);
  assert.match(landing, /href="\/mission-control"[^>]+>OPEN TIDEFORGE/);
  assert.match(landing, /href="#how-it-works"[^>]+>HOW TIDEFORGE WORKS/);
});

test("landing contains only static product capabilities and the compact decision chain", () => {
  for (const text of ["H10 forecast horizon", "5,000 scenarios", "FIX · WAIT · PARTIAL FIX", "PREDICT", "SIMULATE", "DECIDE", "CVaR95", "Cost of Waiting"]) {
    assert.ok(landing.includes(text), text);
  }
  assert.match(landing, /id="how-it-works"/);
  assert.doesNotMatch(landing, /fetch\(|useDemo|server-data/);
});

test("no teammate branding, fake telemetry, current-market claim or private result appears", () => {
  assert.doesNotMatch(landing + visual, /SEA CHARTER|SeaCharter|LATEST OBSERVED|VESSEL TELEMETRY ACTIVE|BDI COMPLIANT|currentPI|1891|INTERNAL_ML_WINNER|Investing\.com|USAGE_RIGHTS|private.validation|guaranteed savings|accuracy percentage|live market feed/i);
  assert.match(visual, /SYNTHETIC ILLUSTRATION · NOT A LIVE VESSEL OR FORECAST/);
});

test("all operational pages retain their original view and shared provider", async () => {
  for (const [route, component] of Object.entries({ "mission-control": "MissionControl", decision: "CharterDecision", "war-room": "ScenarioWarRoom", intelligence: "IntelligenceEvidence", impact: "IndiaImpact" })) {
    const content = await read(`../src/app/(operations)/${route}/page.tsx`);
    assert.ok(content.includes(`return <${component} />`));
  }
  const layout = await read("../src/app/(operations)/layout.tsx");
  assert.match(layout, /<DemoProvider><AppShell>\{children\}<\/AppShell><\/DemoProvider>/);
  const shell = await read("../src/components/app-shell.tsx");
  assert.match(shell, /href: "\/mission-control", label: "Mission Control", code: "01"/);
  assert.match(shell, /aria-current=\{active \? "page" : undefined\}/);
});

test("3D is deferred behind a local still and skipped initially for reduced motion", () => {
  assert.match(visual, /import\("\.\/hero-scene"\)/);
  assert.match(visual, /if \(cancelled \|\| started \|\| motion.matches \|\| document.hidden\) return/);
  assert.match(visual, /src="\/tideforge\/panamax-still.svg"/);
  assert.match(visual, /catch\(\(\) => \{ if \(!cancelled\) setReady\(false\)/);
  assert.doesNotMatch(visual, /from "three"|from "\.\/hero-scene"/);
});

test("animation is bounded, pausable, visibility-aware and touch-scroll friendly", () => {
  assert.match(scene, /Math.min\(window.devicePixelRatio \|\| 1, width < 480 \? 1.25 : 1.5\)/);
  assert.match(scene, /1000 \/ 30/);
  assert.match(scene, /!document.hidden && visible && !paused && !motion.matches/);
  assert.match(scene, /"pointermove", move, \{ passive: true \}/);
  assert.match(css, /touch-action: pan-y/);
  assert.match(visual, /aria-pressed=\{paused\}/);
});

test("scene teardown releases GPU resources, observers, listeners and scheduled work", () => {
  for (const snippet of ["geometry.dispose()", "material.dispose()", "renderer.dispose()", "renderer.forceContextLoss()", "canvas.remove()", "cancelAnimationFrame(frame)", "observer.disconnect()", "intersection.disconnect()", 'removeEventListener("visibilitychange"', 'removeEventListener("pointermove"', 'removeEventListener("webglcontextlost"']) {
    assert.ok(scene.includes(snippet), snippet);
  }
  assert.match(visual, /clearTimeout\(timer\)/);
  assert.match(visual, /scene.current\?\.dispose\(\)/);
});

test("fallback, keyboard controls and responsive layouts keep messaging independent of WebGL", async () => {
  const still = await read("../public/tideforge/panamax-still.svg");
  assert.match(still, /Synthetic Panamax illustration/);
  assert.doesNotMatch(still, /https?:\/\/[^\s"]+\.(?:png|jpg|glb)/);
  assert.match(landing, /className="skip-link" href="#landing-main"/);
  assert.match(visual, /aria-hidden="true"/);
  assert.match(css, /@media \(max-width: 780px\)/);
  assert.match(css, /@media \(max-width: 480px\)/);
  assert.match(css, /color: var\(--muted\)/);
});

test("adapted synthetic hull produces finite bounded geometry with valid indices", async () => {
  // Compile only our reviewed geometry module, not the untrusted ZIP application.
  const require = createRequire(import.meta.url);
  const three = pathToFileURL(require.resolve("three").replace("three.cjs", "three.module.js")).href;
  const source = await read("../src/components/landing/hull-geometry.ts");
  const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext } }).outputText.replace('from "three"', `from ${JSON.stringify(three)}`);
  const { buildHullGeometry } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`);
  const geometry = buildHullGeometry({ length: 20, beam: 3, draft: 2, freeboard: 1.3 }, 40, 10);
  const positions = geometry.getAttribute("position");
  assert.equal(positions.count, 902);
  assert.ok([...positions.array].every(Number.isFinite));
  assert.ok([...geometry.index.array].every(index => index >= 0 && index < positions.count));
  geometry.computeBoundingBox();
  assert.equal(geometry.boundingBox.max.x - geometry.boundingBox.min.x, 20);
  geometry.dispose();
});
