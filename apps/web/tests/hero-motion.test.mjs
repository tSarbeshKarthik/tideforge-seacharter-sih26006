import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/components/landing/motion-controller.ts", import.meta.url), "utf8");
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext } }).outputText;
const { clamp, easeMotion, installHeroMotion } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`);

test("parallax inputs and easing are bounded, finite and converge without overshooting", () => {
  assert.equal(clamp(Infinity, -1, 1), 0);
  assert.equal(clamp(-100, -1, 1), -1);
  assert.equal(clamp(100, -1, 1), 1);
  assert.equal(easeMotion(0, 1, 0), 0);
  let current = 0;
  for (let n = 0; n < 120; n++) {
    const next = easeMotion(current, 1, 1000 / 60);
    assert.ok(next >= current && next <= 1);
    current = next;
  }
  assert.equal(current, 1);
});

test("motion controller idles, freezes, resumes, reduces, suspends and cleans up", () => {
  const names = ["window", "document", "requestAnimationFrame", "cancelAnimationFrame", "IntersectionObserver"];
  const originals = names.map(name => Object.getOwnPropertyDescriptor(globalThis, name));
  const frames = new Map();
  const props = new Map();
  let id = 0, now = 0;
  const observer = {};
  const reduced = Object.assign(new EventTarget(), { matches: false });
  const fine = Object.assign(new EventTarget(), { matches: true });
  const win = Object.assign(new EventTarget(), { matchMedia: query => query.includes("reduced") ? reduced : fine });
  const doc = Object.assign(new EventTarget(), { hidden: false });
  const bounds = { left: 0, top: 0, width: 1440, height: 900 };
  const hero = Object.assign(new EventTarget(), { getBoundingClientRect: () => bounds });
  const toggle = Object.assign(new EventTarget(), { checked: false });
  const root = { querySelector: selector => selector === "[data-hero]" ? hero : toggle, dataset: {}, style: { setProperty: (key, value) => props.set(key, value), removeProperty: key => props.delete(key) } };
  function flush() {
    let count = 0;
    while (frames.size && count++ < 400) {
      const queued = [...frames.values()]; frames.clear(); now += 1000 / 60;
      queued.forEach(callback => callback(now));
    }
    assert.equal(frames.size, 0, "must stop requesting frames once settled");
  }
  function pointer(x, y, pointerType = "mouse") {
    hero.dispatchEvent(Object.assign(new Event("pointermove"), { clientX: x, clientY: y, pointerType }));
  }
  let cleanup;
  try {
    Object.assign(globalThis, {
      window: win, document: doc,
      requestAnimationFrame: callback => { frames.set(++id, callback); return id; },
      cancelAnimationFrame: key => frames.delete(key),
      IntersectionObserver: class {
        constructor(callback) { observer.callback = callback; }
        observe() {}
        disconnect() { observer.disconnected = true; }
      },
    });
    cleanup = installHeroMotion(root);
    flush();
    pointer(1440, 900); flush();
    assert.equal(props.get("--hero-x"), "1.0000");
    assert.equal(props.get("--hero-y"), "1.0000");
    toggle.checked = true; toggle.dispatchEvent(new Event("change"));
    const paused = [...props]; pointer(0, 0); bounds.top = -450; win.dispatchEvent(new Event("scroll"));
    assert.equal(root.dataset.motionState, "paused"); assert.deepEqual([...props], paused); assert.equal(frames.size, 0);
    toggle.checked = false; toggle.dispatchEvent(new Event("change")); flush();
    assert.equal(props.get("--hero-scroll"), "12.000px");
    fine.matches = false; fine.dispatchEvent(new Event("change")); flush();
    pointer(1440, 900, "touch"); flush(); assert.equal(props.get("--hero-x"), "0.0000");
    reduced.matches = true; reduced.dispatchEvent(new Event("change"));
    assert.equal(props.get("--hero-scroll"), "0.000px"); assert.equal(root.dataset.motionState, "paused");
    reduced.matches = false; reduced.dispatchEvent(new Event("change")); flush();
    observer.callback([{ isIntersecting: false }]);
    assert.equal(root.dataset.motionState, "paused"); assert.equal(frames.size, 0);
    observer.callback([{ isIntersecting: true }]); flush();
    doc.hidden = true; doc.dispatchEvent(new Event("visibilitychange")); assert.equal(root.dataset.motionState, "paused");
    doc.hidden = false; doc.dispatchEvent(new Event("visibilitychange")); flush();
    assert.equal(root.dataset.motionState, "running");
    cleanup(); cleanup = null;
    assert.equal(observer.disconnected, true); assert.equal(props.size, 0); assert.equal(frames.size, 0);
    pointer(0, 0); win.dispatchEvent(new Event("scroll")); observer.callback([{ isIntersecting: true }]);
    assert.equal(frames.size, 0); assert.deepEqual(root.dataset, {});
  } finally {
    cleanup?.();
    names.forEach((name, i) => originals[i] ? Object.defineProperty(globalThis, name, originals[i]) : delete globalThis[name]);
  }
});

test("motion remains local, dependency-free, and progressively enhanced", async () => {
  const css = await readFile(new URL("../src/components/landing/landing.module.css", import.meta.url), "utf8");
  assert.doesNotMatch(source, /fetch\(|setInterval|setTimeout|useState|from /);
  assert.match(css, /oceanDrift 18s/);
  assert.match(css, /from \{ transform: scale\(1\); \} to \{ transform: scale\(1.05\)/);
  assert.match(css, /routePulse 9s linear infinite/);
  assert.match(css, /\.routeTrace \.routePulse, \.routeTrace \.routeGlow, \.atmosphere \{ animation-play-state: var\(--scenery-play, running\)/);
  assert.match(css, /\.header:focus-within/);
  assert.match(css, /prefers-reduced-motion: no-preference/);
});
