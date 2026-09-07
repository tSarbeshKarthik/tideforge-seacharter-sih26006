# ADR-003: TideForge light landing experience

Status: Accepted by explicit team request, 2026-09-07.

The authorized light-theme refresh (`1ee3301`) and subsequent landing-only request
supersede ADR-002's historical dark/lime palette and root redirect. The extracted
LandFree source remains preserved. Native TideForge typography, light palette,
wordmark geometry, numbered navigation and intelligence boundaries remain intact.

`/` is a short native Next.js landing page. Because Mission Control previously
occupied `/`, it moves to `/mission-control`. `/decision`, `/war-room`,
`/intelligence` and `/impact` retain their URLs and unchanged view components.
A URL-transparent `(operations)` route group owns the existing DemoProvider and
AppShell, preserving state between operational pages without loading decision
data or the sidebar on the landing page. The shell wordmark links home.

The supplied teammate hero is reference material, not a replacement application
framework. Only its procedural hull/ocean ideas and selected geometry are
adapted. Three.js is lazy-loaded inside a landing-only client boundary. No
React Three Fiber, Drei, Vite, external model/texture fetches, telemetry, or
forecast inputs are introduced. A bundled SVG preserves the visual without JS
or WebGL and for initial reduced-motion visits.

The hero describes capabilities, not operational observations. All vessel,
ocean and path geometry is explicitly synthetic decorative art. Forecasting,
optimization, model flags, data rights, operational provenance and TF-RC01 are
outside this decision and unchanged.

See [package audit](../frontend/landing-source-audit.md) for source boundaries,
adaptations, dependency versions and verification details.
