# Landing hero source audit

## Preflight

2026-09-07: clean `main`, SHA `1ee330134c1be16247b98ddeea0a60bfa91abc36`,
`main...origin/main` divergence `0 / 0` after fetch. Full baseline verification
passed: 507 Python + 21 frontend = 528 tests. `/` rendered MissionControl within
the root DemoProvider/AppShell. The five numbered links were `/`, `/decision`,
`/war-room`, `/intelligence`, `/impact`.

## Supplied source and use basis

- User-supplied teammate ZIP: `sea-charter-ai-final-mobile-optimized.zip`.
- Size: 22,493 bytes; 22 text source/configuration entries.
- SHA-256: `7fc4efa07674863788feef006a6b47365fd4c8ef123f07c50a9361735d8e48c9`.
- Read via ZIP streams, with path traversal/absolute-path and size checks;
  no archive scripts executed. The ZIP and full Vite project are not committed.
- No standalone licence, copyright-owner declaration or asset attribution file
  was supplied in the archive. Adaptation is under the user's express instruction
  to integrate their teammate's code into this team repository, not a claim of
  an independently verified third-party redistribution licence. Confirm ownership
  before redistributing that source outside the team.
- No external model, texture, font, network service, or binary asset in the ZIP.

## Findings

| Area | Finding / disposition |
|---|---|
| Structure | React 18.3, TypeScript 5.5, Vite 5.4, Three 0.167, Fiber 8.17, Drei 9.111; no lockfile. Do not import the old React/Fiber stack into the React 19 Next.js app. |
| Build | Supplied `build` runs `tsc -b && vite build`; README explicitly says it was not installed/built by its author. No lifecycle/install scripts found. Original build was not executed. |
| Confirmed TS error | Compiler diagnostic TS2451, duplicate block-scoped `const setup` in `HeroScene.tsx`, lines 111 and 122, inside one `useFrame` callback. Isolated compiler audit used no archive execution. |
| Camera typing | `useThree().camera` may be orthographic; unconditional `fov`/`aspect` assignment is not safely narrowed. Adapter uses an explicit PerspectiveCamera. |
| Camera work | Projection update and new Vector3 allocations every frame. Adapter updates projection only on resize, uses bounded pointer values and fixed camera framing. |
| Vessel | Procedural indexed hull, seven hatches, tiered bridge, rails; arbitrary art dimensions, not a verified Panamax model/digital twin. Reused curved-hull utility and adapted arrangement. Fitted weather deck to hull instead of original protruding rectangle. |
| Ocean | Four sine waves, shader normals, diffuse/specular/Fresnel shading; technically useful. Reused shader, removed simulation toggle, added output color-space handling; bounded grid at 80×80 versus original maximum 180×180. |
| Motion | Original reduced-motion mode still animates ocean, vessel, camera and random particles. New initial reduced-motion path stays static without downloading Three.js; runtime setting changes stop animation. |
| Responsive | Original width/height breakpoints useful, but several window-size reads only occur at mount. Adapter observes the actual visual container, caps DPR and keeps copy/CTA in normal flow. |
| Input | Original global passive mouse/touch listeners. Adapter uses local passive pointer events with `touch-action: pan-y`; no capture, preventDefault or OrbitControls blocking scrolling. |
| CTAs | Original buttons toggle visual simulation/focus only; nav hash destinations are not real sections. Replaced with direct Mission Control links and one real workflow anchor. |
| Claims | Rejected mock PI 1891, LATEST OBSERVED, PUBLISHED BDI SESSIONS, VALIDATED MODEL, VESSEL TELEMETRY ACTIVE, BDI COMPLIANT, DIGITAL TWIN and NOW/FORECAST path labels. |
| Decoration | Removed random particles, sky dome, submerged glow wake and tiny vessel fittings. No random seed or operational simulations are involved in the deterministic decorative adapter. |
| Global styles | Rejected original body overflow lock, 100vh absolute layout, conflicting tokens, neon status dots and backdrop blur. New CSS module uses existing TideForge tokens. |
| Reliability | Added delayed dynamic import, bundled still, WebGL/context-loss fallback, pause button, visibility/intersection suspension and explicit cleanup. |

## Adapted files and dependencies

`hull-geometry.ts` preserves the supplied hull utility with synthetic/source
headers. `ocean.ts` adapts the supplied shader. `vessel.ts` adapts hatch/bridge/rail
layout into plain Three.js. `hero-scene.ts` and `hero-visual.tsx` are native lifecycle
adapters. `panamax-still.svg` is a local synthetic fallback, not a data asset.
Landing copy/navigation/styles are native TideForge components.

Added exact runtime dependency `three@0.185.1` (MIT), plus
`@types/three@0.185.4` (MIT, development only) and its type dependencies. No new
frontend framework. No remote asset dependencies. Three.js's MIT notice remains
in its installed package and is copied verbatim to the bundled
`/tideforge/three-LICENSE.txt`; retain dependency licences when distributing builds.

Cleanup follows the [Three.js resource disposal guidance](https://threejs.org/manual/en/cleanup.html):
tracked geometries/materials are disposed, observers/listeners removed, RAF
cancelled, renderer disposed, context released, and canvas removed on teardown.
Rendering uses [WebGLRenderer](https://threejs.org/docs/#WebGLRenderer) with a
1.25 mobile / 1.5 desktop DPR cap and at most 30 animation updates per second.

## Verification scope

The original archive is not certified as a working application. The adapted
Next.js integration is the build/test target. Existing functional tests are
retained; focused landing tests cover routes/copy/claims, static fallback,
lifecycle guards and finite indexed hull geometry. Browser checks cover direct
entry, active operational navigation, responsive widths, fallback and motion.
No backend, model, API handler, scenario, economics, feasibility or data files
are changed.

Final local verification: 507 Python + 31 frontend = **538 tests**, including all
528 baseline tests unchanged. ESLint, TypeScript, production build, Ruff, mypy,
full `npm run verify`, `npm audit` (zero vulnerabilities) and `pip check` passed.
Next.js generated route types were refreshed after the route-group move; stale
development validators are generated cache, not a source-code fix.

Chromium production checks at 1440×900, 1280×800, 1024×768, 768×1024, 390×844 and
320×740 found no page-level horizontal overflow. The primary CTA remained above
the fold at all six sizes. Direct CTA/navigation, workflow anchor, static
reduced-motion visit, unavailable WebGL, context loss, pause/resume, runtime
reduced-motion changes, hidden-document suspension and teardown after client
navigation were exercised. No normal-mode browser errors or external requests
were observed. These are local/browser checks, not a physical-device GPU benchmark.

Observed production JavaScript requests (decimal bytes; gzip is a local
per-file compression estimate, not measured wire transfer):

| Visit | Minified JS | Gzip estimate |
|---|---:|---:|
| Landing, static/reduced motion | 480,580 | 143,745 |
| Landing, 3D loaded | 1,022,252 | 278,465 |
| Deferred Three.js + scene difference | 541,672 | 134,720 |
| Direct Mission Control | 549,941 | 165,196 |

The single deferred 3D chunk was absent from both the static landing and direct
Mission Control request sets. These totals include the shared React/Next.js
runtime; they are not all new landing code. No CDN/model/texture request is needed.
