# SIH26006 forecast-first alignment record

## Preflight

- Branch: `main`; HEAD and `origin/main`:
  `74fe6d5068134637bea973e0ee73df6d26c73e08`; divergence 0/0.
- Initially only `apps/web/next-env.d.ts` differed: Next.js had generated
  development type paths. Baseline production build regenerated the original
  paths, restoring a clean tree without manually discarding user work.
- Full baseline verification: **630 passed (581 Python + 49 frontend)**.
- Navigation: Mission Control → Charter Decision → War Room → Intelligence → India Impact.
- Landing headline: “Charter with foresight, not guesswork.” Supporting copy:
  “Evaluate charter timing and exposure before you commit. TideForge brings freight
  signals, scenario simulation and governed decision support together for
  bulk-import planning.” Capabilities: Predict / Simulate / Decide. Workflow
  opened with “Frame the procurement decision”. Command-center links opened Mission Control.
- Mission Control: recommendation first, route and risk next, historical forecast
  and feasibility below, then voyage economics. The result was FIX 100%.
- Model modes: official `BASELINE_WINNER` H14 index-point research contract;
  frozen-before-evaluation v6.4 H10 internal market model; extended-history v8 H10
  internal point model. Server selector `off` / `v64` / `v8`, default off unless
  the legacy flag enables v6.4. v8 probabilistic serving remains disabled. The
  browser smoke check observed the existing backend serving v8; no environment
  selector, artifact, dependency, training or inference implementation was changed.

## Alignment and evidence boundary

Landing copy, metadata, README and demo narrative now lead with freight
forecasting. Cinematic imagery, layout, motion, Source Sans 3 and both CSS systems
are unchanged. `/freight-forecast` is the first navigation item and command-center
destination; all five original operational routes remain available.

The new surface distinguishes the production route-rate target from today's
market models. Route-specific USD/MT remains **awaiting fixture-rate target
data**, not zero, voyage cost divided by cargo, a markup, or a PI coefficient.
It uses the actual backend-selected internal signal when available; H14 index
quantiles are never relabelled as H10/v8 uncertainty. Missing or malformed
signals stay unavailable. Model uncertainty and hypothetical simulation remain
separate. Proposed enterprise fixture, licensed market, bunker and AIS inputs
are explicitly not represented as installed/live feeds.

Mission Control explains freight outlook → physical feasibility → voyage
economics → risk simulation → charter recommendation. Charter Decision is the
downstream consumer; War Room shocks remain unchanged assumptions, not forecasts.
Intelligence explicitly prohibits PI-to-USD/MT conversion. India Impact describes
the intended downstream value pathway without claiming measured improvement.
The full judge response and problem-statement mapping are in `judge-facts.md`;
the seven-stop and emergency sequences are in `sih-demo-runbook.md`.

## Verification result

- **656 passed: 586 Python + 70 frontend**. All original test cases retained;
  obsolete copy/navigation expectations and their three presentation hashes
  updated for this explicitly approved pass. Added 21 frontend and 5 Python cases.
- ESLint, TypeScript, Next.js production build, Ruff, mypy and full `npm run verify`
  passed. npm audit: zero vulnerabilities. pip check: no broken requirements.
- Browser: all six operational routes returned HTTP 200. Thirty responsive
  checks at widths 1440/1024/768/390/320 passed without horizontal overflow or
  browser errors. Landing CTA remained above the fold at 1440×900, 1366×768,
  390×844 and 320×740 and opened `/freight-forecast`.
- All existing displayed quantitative/reference evidence matched the earlier UI
  snapshot exactly, including Mission Control and India Impact. The existing
  hypothetical Freight opportunity transition and reset worked unchanged.
- Model and registry pins, reference economics, decision inputs/results, objective,
  shock definitions and backend implementation are unchanged. The $952.66K /
  $12.70 per MT values remain implied scenario economic cost, never a freight-rate
  forecast. No training or evaluation was rerun.
- Browser screenshots/reports are local ignored diagnostics under `.tmp/ui-smoke/`.
  No raw research inputs or private model artifacts enter this change.
