# TideForge SIH decision war room — demo runbook

## Purpose and non-negotiable boundary

This is a deterministic prototype demonstration for SIH26006. It is not an actual
SAIL charter instruction, live market view, verified savings claim, port clearance,
or navigational passage plan. TF-RC01 mixes authoritative reference facts with
explicit synthetic scenario assumptions and unresolved operational facts.

## Start the demo

From the repository root, use two PowerShell terminals:

```powershell
# Terminal 1 — decision intelligence API
npm run py:dev

# Terminal 2 — web application
npm run dev
```

Open `http://localhost:3000` and select **ENTER COMMAND CENTER**. Mission Control
is directly available at `http://localhost:3000/mission-control`; its header
should show **API connected**. The landing vessel/ocean is a synthetic illustration,
not telemetry or a forecast, and has a static fallback if WebGL is unavailable.
If the API
is not reachable, Mission Control can display the checked-in TF-RC01 reference
artifacts with **Reference artifact fallback** or **API partial**. Forecast and
historical-replay values remain unavailable rather than being synthesized. Shock
evaluation has no fallback and fails closed.

To use a different API origin on the server, set
`TIDEFORGE_INTELLIGENCE_API_URL` before starting Next.js.

## Reliable 2–4 minute judge sequence

1. **Mission Control (35 seconds).** Point to the prototype warning first. Explain
   that the decision engine evaluated the 5,000 seeded scenarios returned by the
   API. Show the prominent action, fixation, vessel class, contract structure,
   route trace, feasibility gate and Panamax Index signal.
2. **Charter Decision (40 seconds).** Open the ranked alternatives. Define CVaR95
   as mean cost in the worst 5% of simulated outcomes. Show the deterministic
   “Why this decision?” factors and the scenario fingerprint.
3. **War Room (50 seconds).** Select **Freight opportunity transition** (the
   existing `FREIGHT_DROP` family). State both displayed assumptions before the
   live backend result: open-freight movement shifts down 40 percentage points
   and open-vessel availability shifts up 10 percentage points, from 85% to 95%.
   Point to **HYPOTHETICAL STRESS/OPPORTUNITY SCENARIO** and
   **SCENARIO_ASSUMPTION**. The deterministic result changes from **FIX 100%** to
   **PARTIAL_FIX 80%**. Its $2,767,263.18 objective is $9,705.34 below the
   scenario's full-fix alternative and $4,434.97 below the 60%-fix runner-up.
   Show the base/scenario cost and risk deltas, then reset to base case. Never
   describe this overlay as a forecast or current market condition.
4. **Intelligence + Evidence (40 seconds).** Show p10/p25/p50/p75/p90 in index
   points and the historical as-of replay. Emphasize **BASELINE WINNER**: ML was
   not promoted because persistence remained stronger on the untouched test.
   Open a source link or the global Evidence drawer.
5. **India Impact (25 seconds).** Discuss decision discipline: procurement
   continuity, foreign-exchange exposure, auditability and transparent risk.
   Call the displayed comparison “scenario-estimated,” never verified savings.

## 90-SECOND EMERGENCY DEMO

1. **Mission Control.** Point to the prototype boundary, 5,000 seeded scenarios,
   feasibility gate and evidence-backed route trace.
2. **Recommendation.** State the unchanged base result: **FIX 100%** under the
   governed TF-RC01 assumptions; this is prototype decision support, not a SAIL
   charter instruction.
3. **War Room scenario.** Open War Room and select **Freight opportunity
   transition**. Read the two assumption chips: open freight **−40 percentage
   points** and vessel availability **+10 percentage points (85% → 95%)**.
4. **Changed/retained decision.** Show the live **FIX 100% → PARTIAL_FIX 80%**
   transition. Say that the algorithm, seed, objective policy and risk weights
   were retained; only the labelled scenario variables changed.
5. **India Impact.** Connect the result to disciplined timing, supply continuity,
   foreign-exchange exposure and an auditable procurement rationale—not claimed
   savings.
6. **Closing statement.** “TideForge does not force drama. Under the base case it
   fixes; under this explicit hypothetical opportunity it leaves 20% open because
   that strategy wins the same transparent risk-adjusted objective.”
7. **Run complete verification.** Before presenting, run `npm run verify`; never
   improvise values if either service is unavailable.

## If something is unavailable

- Click **Retry connection** once after confirming the API is running.
- A fallback banner is expected and safe when only the static reference artifact
  is available; do not describe it as a live recomputation.
- If a shock fails, keep the base decision on screen and state that TideForge does
  not fabricate scenario results.
- Never improvise market rates, port conditions, savings, model accuracy, or SAIL
  facts during the demonstration.

## Pre-demo check

```powershell
npm run verify
npm run audit
```

Then visit `/`, `/decision`, `/war-room`, `/intelligence`, and `/impact`; execute
all six shock presets once; confirm the warning, evidence drawer, DOI link and
responsive layout at 1366×768.
