# ADR-002: Originkit Lander as Fixed Frontend Design Foundation

**Status:** Accepted
**Date:** 2026-09-04
**Deciders:** TideForge Team
**Competition:** SIH2026 · SIH26006

---

## Context

TideForge requires a production-quality frontend for the SIH2026 presentation and potential post-competition commercialization. The team evaluated building a custom design system from scratch versus adopting an existing high-quality template.

**Originkit Lander** is a premium Next.js template built for SaaS and product landing pages. It provides:
- Production-ready component architecture
- High-quality visual design baseline
- Next.js App Router compatibility
- TypeScript support
- Tailwind CSS integration

---

## Decision

**TideForge adopts Originkit Lander as its fixed design foundation.**

The current `apps/web` contains a minimal placeholder page only. The official Lander template will be extracted and integrated as the **immediate next task** after Recovery Phase A foundation is confirmed stable.

### Integration Instructions (Phase B)

1. Obtain the Originkit Lander template from `https://originkit.io`.
2. Extract the template files to a staging directory.
3. Merge into `apps/web/` preserving all Lander component structure.
4. Replace the placeholder `src/app/page.tsx` with the Lander home page.
5. Adapt Lander components for TideForge brand (name, colours, content).
6. Do NOT redesign the component architecture — adapt content within it.
7. Commit under: `feat(web): integrate Originkit Lander template`

### Constraints

| Rule | Detail |
|---|---|
| Do not replace Lander without ADR | Any design system change requires team consensus |
| Do not add alternative UI frameworks | No Shadcn, MUI, Chakra, Ant Design alongside Lander |
| Do not introduce new design tokens | Use Lander's design tokens; extend carefully |
| Do not skip Lander for "speed" | The placeholder is temporary; Lander is mandatory |

---

## Consequences

- All TideForge dashboard components must be built within the Lander framework.
- AI agents must not attempt to rebuild or replace the design system.
- Recovery Phase A placeholder page is explicitly temporary.

---

## Supersession

This ADR may only be superseded if Originkit ceases to be maintainable or if the team makes a formal decision to adopt a different design system, documented in a new ADR.
