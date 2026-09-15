# TideForge SIH freight forecasting — demo runbook

## Purpose and non-negotiable boundary

**Freight forecasting first. Charter optimization second.** Lead with the
predictive problem, then show the downstream operational value.

This is a deterministic prototype demonstration for SIH26006. It is not an actual
SAIL charter instruction, live market view, verified savings claim, port clearance,
or navigational passage plan. TF-RC01 mixes authoritative reference facts with
explicit synthetic scenario assumptions and unresolved operational facts.

## Start the demo

Judge-ready response:

> Freight-rate forecasting is the primary predictive problem. Our current open-data
> prototype forecasts Panamax market movement because we do not have a licensed
> route-specific fixture-rate target. In deployment, historical fixture rates become
> the supervised USD/MT target, while Panamax index, bunker price, vessel availability,
> distance, timing and port conditions become model features. The charter optimizer
> is the downstream consumer of that forecast.

> Forecasting creates value when it changes the chartering decision; the optimizer
> is therefore downstream application, not a replacement for freight forecasting.

Do not imply the current TF-RC01 recommendation changed because of model selection:
its governed sensitivity and cap remain zero. The War Room transition below is a
separate labelled hypothetical assumption change.

From the repository root, use two PowerShell terminals:

```powershell
# Terminal 1 — decision intelligence API
npm run py:dev

# Terminal 2 — web application
npm run dev
```

Open `http://localhost:3000` and select **Enter Command Center** to open
`/freight-forecast` before Mission Control. The shared header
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

1. **Landing (10 seconds).** “Forecast freight before you charter.” Enter the
   command center; do not start with procurement or the FIX recommendation.
2. **Freight Forecast (45 seconds).** Show Hay Point / DBCT → Paradip, Panamax,
   the 75,000 MT scenario voyage basis, actual served market quantity and horizon.
   State “Route-rate forecast: awaiting fixture-rate target data.” Explain the
   future fixture-rate USD/MT target and candidate market, route, vessel and cost
   inputs. H14 research index quantiles are not H10 internal-model intervals.
3. **Mission Control (25 seconds).** Point to the prototype warning first. Explain
   that the decision engine evaluated the 5,000 seeded scenarios returned by the
   API. Show the prominent action, fixation, vessel class, contract structure,
   route trace, feasibility gate and Panamax Index signal.
   Follow freight outlook → physical feasibility → voyage economics → risk
   simulation → charter recommendation. The $952.66K / $12.70 per MT voyage values
   are IMPLIED VOYAGE ECONOMIC COST, not FORECAST FREIGHT RATE.
4. **Charter Decision (30 seconds).** Read the SPOT and **Contract of Affreightment
   (COA) / multi-voyage contract** definitions above the ranked alternatives.
   Explain: freight forecast → market-entry timing / uncertainty → SPOT vs
   multi-voyage contract comparison → fixation exposure → FIX / WAIT / PARTIAL FIX.
   “TideForge evaluates when repeated spot chartering should remain optimal and
   when short- or medium-term multi-voyage coverage becomes preferable.”
   Point out that the base reference result remains **FIX / 100% / SPOT /
   TF-RC01-SPOT-FIX-100**. COA is not forced to win: multi-voyage coverage must
   outperform repeated spot exposure on risk-adjusted economics. This prototype
   compares assumed SPOT and COA-style capacity, not a full multi-voyage inventory
   schedule. See `judge-facts.md` for the full jury answer and forecast boundaries.
   Define CVaR95
   as mean cost in the worst 5% of simulated outcomes. Show the deterministic
   “Why this decision?” factors and the scenario fingerprint.
5. **War Room (45 seconds).** Stress-test the outlook's implications, not its
   historical model accuracy. Select **Freight opportunity transition** (the
   existing `FREIGHT_DROP` family). State both displayed assumptions before the
   live backend result: open-freight movement shifts down 40 percentage points
   and open-vessel availability shifts up 10 percentage points, from 85% to 95%.
   Point to **HYPOTHETICAL STRESS/OPPORTUNITY SCENARIO** and
   **SCENARIO_ASSUMPTION**. The deterministic result changes from **FIX 100%** to
   **PARTIAL_FIX 80%**. Its $2,767,263.18 objective is $9,705.34 below the
   scenario's full-fix alternative and $4,434.97 below the 60%-fix runner-up.
   Show the base/scenario cost and risk deltas, then reset to base case. Never
   describe this overlay as a forecast or current market condition.
6. **Intelligence + Evidence (30 seconds).** Explain “Market forecast vs route
   freight rate” and the prohibited direct conversion. Show p10/p25/p50/p75/p90 in index
   points and the historical as-of replay. Emphasize **BASELINE WINNER**: ML was
   not promoted because persistence remained stronger on the untouched test.
   Open a source link or the global Evidence drawer.
7. **India Impact (20 seconds).** Explain the intended pathway: better freight
   forecast → better charter timing → reduced freight exposure → stronger procurement
   continuity → steel supply-chain resilience. Preserve foreign-exchange exposure,
   auditability and transparent risk boundaries; do not claim measured improvements.
   Call the displayed comparison “scenario-estimated,” never verified savings.

## 90-SECOND EMERGENCY DEMO

1. **Landing → Freight Forecast.** Read “Forecast freight before you charter.”
   Show the market signal first and state the absent fixture-rate target. No
   numeric route-rate forecast exists. Market/index signal ≠ USD/MT route rate.
2. **Mission Control → Charter recommendation.** Point to the prototype boundary,
   5,000 seeded scenarios, feasibility gate and evidence-backed route trace.
   State the unchanged base result: **FIX 100%** under the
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
6. **Intelligence / closing statement.** “Freight forecasting first. Charter
   optimization second. Our prototype forecasts market movement; historical
   fixture-rate targets unlock a supervised route-rate predictor. The optimizer
   applies that outlook downstream.” Point to the market/rate distinction and
   source provenance; the hypothetical transition is not model-accuracy evidence.
7. **Run complete verification.** Before presenting, run `npm run verify`; never
   improvise values if either service is unavailable.

## If something is unavailable

When presenting or selecting **Severe weather disruption**, read the subtitle:
**“Hypothetical stress scenario — not a weather forecast.”** TideForge does not
forecast weather or cyclones. This selection manually applies a hypothetical
operational shock to the existing charter recommendation using delay, waiting
and productivity assumptions. It does not predict an event or its probability.
A future production system could ingest an authoritative external weather forecast
as an input; no such live feed or IMD/AIS/weather integration exists here.
Keep the displayed assumption magnitudes and quantitative outputs unchanged.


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

Then visit `/`, `/freight-forecast`, `/mission-control`, `/decision`, `/war-room`,
`/intelligence`, and `/impact`; execute
all six shock presets once; confirm the warning, evidence drawer, DOI link and
responsive layout at 1366×768.
