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

Open `http://localhost:3000`. The header should show **API connected**. If the API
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
3. **War Room (50 seconds).** Select **Cyclone disruption**. Wait for the live
   backend result. If the recommendation remains unchanged, say: “The decision
   was retained, but the risk/cost profile changed.” Show the changed-input chips
   and cost/risk deltas. Reset to base case.
4. **Intelligence + Evidence (40 seconds).** Show p10/p25/p50/p75/p90 in index
   points and the historical as-of replay. Emphasize **BASELINE WINNER**: ML was
   not promoted because persistence remained stronger on the untouched test.
   Open a source link or the global Evidence drawer.
5. **India Impact (25 seconds).** Discuss decision discipline: procurement
   continuity, foreign-exchange exposure, auditability and transparent risk.
   Call the displayed comparison “scenario-estimated,” never verified savings.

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
