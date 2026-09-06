import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const css = await readFile(new URL("../src/app/globals.css", import.meta.url), "utf8");
const views = await readFile(new URL("../src/components/demo-views.tsx", import.meta.url), "utf8");
const logo = await readFile(new URL("../public/landfree/images/tideforge-wordmark.svg", import.meta.url), "utf8");
const tokens = Object.fromEntries([...css.matchAll(/--([\w-]+):\s*(#[\da-f]{6});/gi)].map(([, key, value]) => [key, value]));

function luminance(hex) {
  const rgb = hex.slice(1).match(/../g).map((channel) => {
    const value = parseInt(channel, 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722;
}

function contrast(first, second) {
  const values = [luminance(tokens[first]), luminance(tokens[second])].sort((a, b) => b - a);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

test("primary app theme is light with no legacy neon or dark surface tokens", () => {
  assert.equal(tokens.canvas, "#f7fbff");
  assert.equal(tokens.surface, "#ffffff");
  assert.equal(tokens["accent-soft"], "#e6f3ff");
  assert.match(css, /color-scheme: light/);
  assert.doesNotMatch(css + views + logo, /#(?:dbfb36|dcfc36|050505|080908|090a09|0b0c0c)|rgba\(219,\s*251,\s*54|var\(--lime/gi);
});

test("normal text, links and status text exceed WCAG AA on all light surfaces", () => {
  for (const foreground of ["text", "muted", "dim", "accent-strong", "info", "amber", "red"]) {
    for (const background of ["canvas", "surface", "surface-secondary", "accent-soft", "warning-soft", "error-soft"]) {
      assert.ok(contrast(foreground, background) >= 4.5, `${foreground} on ${background}`);
    }
  }
  assert.ok(contrast("surface", "accent-strong") >= 4.5, "primary button and skip-link text");
});

test("focus, chart signals and interactive borders exceed non-text contrast minimum", () => {
  for (const foreground of ["accent-strong", "text", "control-line"]) {
    for (const background of ["canvas", "surface", "surface-secondary", "accent-soft"]) {
      assert.ok(contrast(foreground, background) >= 3, `${foreground} on ${background}`);
    }
  }
  assert.match(css, /:focus-visible[^}]+outline: 2px solid var\(--accent-strong\)/);
  assert.match(css, /\.quantile-band[^}]+border-block: 1px solid var\(--accent-strong\)/);
});

test("warnings and errors remain amber and red, distinct from informational blue", () => {
  assert.equal(tokens.amber, "#92400e");
  assert.equal(tokens.red, "#b91c1c");
  assert.match(css, /\.source-badge\.research[^}]+color: var\(--amber\)/);
  assert.match(css, /\.inline-error b[^}]+color: var\(--red\)/);
  assert.match(css, /\.decision-change\.changed > span[^}]+color: var\(--amber\)/);
  assert.match(css, /\.source-badge\.authoritative[^}]+color: var\(--accent-strong\)/);
});

test("active navigation, selected scenarios and internal ML use explicit light treatments", () => {
  assert.match(css, /\.nav-link\.active \{[^}]+background: var\(--accent-soft\); color: var\(--accent-strong\)/);
  assert.match(css, /\.shock-button\.active \{[^}]+border-color: var\(--accent-strong\); background: var\(--accent-soft\)/);
  assert.match(css, /\[aria-label="Internal ML serving mode"\][^}]+background: var\(--accent-soft\)/);
  assert.match(css, /\[aria-label="Internal ML serving mode"\][^}]+overflow-wrap: anywhere/);
  assert.match(css, /\.selected-row td:first-child[^}]+var\(--accent-strong\)/);
});

test("existing wordmark and route use blue/navy with unchanged geometry contracts", () => {
  assert.match(logo, /viewBox="0 0 169 34"/);
  assert.equal((logo.match(/<path /g) ?? []).length, 2);
  assert.match(logo, /<g fill="#1D4ED8">/);
  assert.match(logo, /fill="#0F172A"[^>]*>TideForge<\/text>/);
  assert.match(views, /stopColor="var\(--accent-strong\)"/);
  assert.match(views, /stopColor="var\(--text\)"/);
  assert.match(css, /\.route-map \{[^}]+background: var\(--surface-secondary\)/);
});
