# LandFree Visual Foundation

TideForge preserves the official Originkit LandFree static export in
`apps/web/public/landfree/`. The Next.js root route redirects to
`/landfree/index.html`; the export is not embedded in an iframe and is not used as an
application or intelligence layer.

## Source and integrity

- Reference extraction: `.tmp/originkit/landfree/` (ignored by Git and left unchanged)
- Integrated copy: `apps/web/public/landfree/`
- Reference `index.html` SHA-256:
  `C6C489D82B0AFD211FE3B2A2417DB6C5E524F053950DDF09BCDE25A6C383F6E3`
- Reference inventory at adoption: 170 files, 22,417,334 bytes

The integrated copy preserves the original assets, local fonts, responsive breakpoints,
Framer modules, animations, media, and the visible **Template By Praha** attribution. No
licence, notice, or README file was present in the extraction, so the attribution was retained.
TideForge-specific edits are intentionally limited to metadata, the wordmark, primary copy,
inactive sales links, responsive handling for the longer headline, local asset-path fixes, and
neutralization of template prices, metrics, contact details, and testimonials.

## Application boundary

The static export owns the visual foundation only. Maintainable operational routes and
components belong under `apps/web/src/`. Forecasting, feasibility, voyage economics,
simulation, optimization, provenance, and decision logic must not be implemented in the
generated export.

## External dependencies and links

The Framer-generated modules retain references to Framer-hosted image and font origins used
by the template runtime. The unused Framer editor-bar loader and remote module-preload hints
are disabled. The page also retains attribution and example outbound links to Praha/Produce UI
and social platforms, plus template showcase destinations. These links and resources must
never receive TideForge operational data. The extracted Cal.com and Lemon Squeezy sales
destinations are disabled in the integrated copy.

The newsletter and contact forms are visual template elements only; no TideForge service is
connected to them.
