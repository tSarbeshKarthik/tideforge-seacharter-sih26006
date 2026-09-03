# ADR-002: Originkit Frontend Design Foundation

**Current Status:** Accepted — LandFree
**Previous Decision:** Originkit Lander — **SUPERSEDED**
**Date:** 2026-09-04
**Deciders:** TideForge Team
**Competition:** SIH2026 · SIH26006

---

## Context

TideForge requires a production-quality frontend for the SIH2026 presentation and potential post-competition commercialization. The team evaluated building a custom design system from scratch versus adopting an existing high-quality template.

Recovery Phase A selected Originkit Lander as the intended frontend foundation. The project
subsequently made an explicit design decision to use Originkit LandFree instead because its
dark, editorial, spatial visual language better matches TideForge's intended identity.

The official Originkit CLI extraction is a Framer-generated static HTML/JavaScript export. It
is visual source material, not maintainable application architecture.

---

## Decision

**TideForge adopts Originkit LandFree as its fixed visual design foundation.**

The verified official export is preserved under `apps/web/public/landfree/` instead of being
manually recreated. The Next.js root redirects to its static entry point.

LandFree establishes these visual principles:

- Dark / near-black foundation and high-contrast lime accent
- Deep grid and spatial backgrounds with luminous focal graphics
- Large editorial typography and strong whitespace
- Rounded floating navigation and restrained glass/dark cards
- Layered motion with a futuristic but readable hierarchy

### Application Boundary

| Concern | Implementation |
|---|---|
| Marketing / visual foundation | Preserved LandFree static source |
| Operational application | Native Next.js components and routes |
| Backend intelligence | FastAPI / Python under `services/intelligence/` |
| Domain contracts | TypeScript in `packages/domain/` and Pydantic models |

The static export must never dictate forecasting, ingestion, feasibility, voyage, simulation,
optimization, backend contracts, or domain-model architecture.

### Constraints

| Rule | Detail |
|---|---|
| Do not replace LandFree without ADR | Any design-foundation change requires team consensus |
| Do not manually recreate the export | Preserve the official extracted source |
| Keep business logic native | Generated HTML and JS are never an operational application layer |
| Extend the visual language | Native screens should reuse its typography, spacing, palette, cards, motifs, and motion principles |

---

## Consequences

- The repository carries approximately 22 MB of generated visual assets by design.
- Generated Framer code is reviewed as third-party static material, not hand-maintained source.
- The visible “Template By Praha” attribution remains because no extracted licence file states
  that it may be removed.
- The export retains some Framer runtime and asset-host references; these are external visual
  dependencies and must not receive TideForge operational data.

---

## Supersession

The earlier Lander decision is superseded by this amendment. The current LandFree decision may
only be superseded by a new ADR approved by the team.
