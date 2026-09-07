import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import test from "node:test";

const base = new URL("../src/components/landing/", import.meta.url);
const read = path => readFile(new URL(path, base), "utf8");
const hash = value => createHash("sha256").update(value).digest("hex");
const css = await read("landing.module.css");

test("editorial font is pinned, licensed, locally delivered and landing-scoped", async () => {
  const source = JSON.parse(await read("fonts/source.json"));
  const font = await readFile(new URL(`fonts/${source.asset}`, base));
  assert.equal(font.subarray(0, 4).toString(), "wOF2");
  assert.equal(hash(font), source.sha256);
  assert.match(await read("fonts/OFL.txt"), /SIL OPEN FONT LICENSE Version 1.1/);
  const landing = await read("landing-page.tsx");
  assert.match(landing, /from "next\/font\/local"/);
  assert.match(landing, /styles.landing\} \$\{editorialSans.variable/);
  assert.match(css, /font-family: var\(--font-landing\)/);
  assert.doesNotMatch(css, /var\(--mono\)|text-transform: uppercase/);
  for (const path of ["../../app/layout.tsx", "../../app/(operations)/layout.tsx", "../../app/globals.css"]) {
    assert.doesNotMatch(await read(path), /font-landing|SourceSans3|editorialSans/);
  }
});

test("typography pass preserves the approved artwork and all cinematic timing rules", async () => {
  const artwork = await readFile(new URL("../public/tideforge/cinematic-panamax-v2.webp", import.meta.url));
  assert.equal(hash(artwork), "972fccaada22e37f1669f72a66e99329e1ad4ad6735a840fea99a3a875a71705");
  const motion = css.slice(css.indexOf("@media (prefers-reduced-motion: no-preference)"), css.indexOf(".capabilities {")).replace(/\r\n/g, "\n");
  assert.equal(hash(motion), "0b58ab8e0863d623da3055cd3b1153213302cc56585183a5a71ec2be217f6661");
  assert.match(css, /\.copy h1 \.headlineFirst \{ font-size: \.68em/);
  assert.match(css, /\.copy h1 \.headlineLast \{ font-size: \.83em/);
});

test("pause button exposes pressed state and preserves the native no-JS contract", async () => {
  const pause = await read("pause-control.tsx");
  assert.match(pause, /type="button" hidden=\{!hydrated\} aria-pressed=\{paused\}/);
  assert.match(pause, /Pause motion/); assert.match(pause, /Resume motion/);
  assert.match(pause, /htmlFor="landing-motion-toggle" hidden=\{hydrated\}/);
  assert.match(pause, /data-motion-toggle hidden=\{hydrated\}/);
  assert.match(pause, /dispatchEvent\(new Event\("change", \{ bubbles: true \}\)\)/);
  assert.match(css, /\.motionControl:has\(\.motionToggle:checked\) \.resumeLabel/);
  assert.match(css, /\.motionControl \[hidden\] \{ display: none !important/);
});
