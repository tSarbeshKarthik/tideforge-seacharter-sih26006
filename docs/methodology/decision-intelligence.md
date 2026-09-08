# Charter decision intelligence methodology

## Scope and boundaries

The engine quantitatively compares `FIX`, `WAIT`, and `PARTIAL_FIX` for a
supplied procurement obligation. It is a bounded scenario optimizer, not a
forecasting model, fixture source, contractual laytime engine, or LLM. It does
not train or tune the installed historical forecast.

The installed research target is the **Panamax market index in index points**.
It may enter only as `FREIGHT_MARKET_REGIME_SIGNAL`. Independently supplied
candidate terms in USD/MT remain separate. No index-point-to-USD/MT conversion
exists or is permitted.

## Scenario generation and common random numbers

A `ScenarioDefinition` supplies triangular bounds for open freight-rate and
bunker-price movement, origin/destination waiting, loading/discharge
productivity, and schedule delay. It also supplies open-vessel availability and
fixed-capacity reliability.

All distributions in the reference scenario carry `SCENARIO_ASSUMPTION`. They
are prototype policy inputs, not calibrated SAIL probabilities. NumPy's seeded
generator samples the arrays once. Every candidate and fixation fraction
consumes those same arrays (common random numbers), so comparison is paired and
fair. The SHA-256 fingerprint covers the full definition, explicit market-regime
adjustment, and generated arrays. The count, seed, deterministic generated-at
value, assumptions and fingerprint are returned.

The reference count is 5,000 and seed is 26006. Equal triangular bounds are a
deterministic point mass, supporting exact tests and declared stress states.

## Strategy economics and risk metrics

For fixation fraction `f`, cargo `Q`, supplied fixed term `R_fixed`, supplied
future/open term `R_open`, and sampled open change `g_s`:

```text
Freight_s(f) = Q f R_fixed + Q (1-f) R_open (1+g_s)
```

The engine adds supplied non-freight cost, sampled bunker cost, and supplied
daily time cost over voyage and review time. Input owners must define commercial
cost boundaries consistently; TideForge infers no discount and suppresses no
cost line.

Each strategy reports expected, median, p90 and p95 economic cost; threshold
exceedance; late-delivery and shortfall probabilities; expected shortfall,
waiting and late days; and feasibility.

`CVaR95` is the arithmetic mean of the worst `ceil(0.05 × N)` monetized
scenario exposures. Exposure includes economic cost plus explicitly configured
per-scenario delay and supply-shortfall consequences. This makes tail risk
responsive to independent capacity failures while keeping penalties visible.

## Transparent objective and risk profiles

The score is minimized:

```text
E[economic cost]
+ w_cvar × max(0, CVaR95[monetized exposure] - E[monetized exposure])
+ delay_penalty_USD_per_day × E[late days]
+ shortfall_penalty_USD_per_MT × E[shortfall MT]
+ feasibility penalty
```

There are no hidden weights. The external
`data/reference/decision/policy-profiles-v1.json` defines `COST_FOCUSED`,
`BALANCED`, and `SUPPLY_SECURITY`. These are prototype
`POLICY_CONFIGURATION`, not empirically estimated truth. The API requires the
full selected policy in each request.

## Enumeration and feasibility

The optimizer exhaustively evaluates every supplied candidate and permitted
fixation fraction. The default grid is 0%, 20%, 40%, 60%, 80%, and 100%.
The winning fraction maps to `WAIT`, `PARTIAL_FIX`, or `FIX`; none is
preselected. Ties resolve deterministically by expected cost and strategy ID.

A `REJECTED` candidate is excluded and can never win. `CONDITIONAL` and
`UNKNOWN` retain warnings and receive the explicit policy penalty. If every
candidate is rejected, the result is `NO_EXECUTABLE_STRATEGY` without a
recommendation.

## Cost of Waiting

Full-fix and full-wait strategies use paired futures. Let
`D_s = Cost_wait,s - Cost_fix,s`:

```text
expected benefit from waiting = E[max(-D_s, 0)]
expected downside from waiting = E[max(D_s, 0)]
downside-tail exposure = CVaR95(max(D_s, 0))
expected cost difference = E[D_s]
capacity/schedule penalty difference = E[Penalty_wait,s - Penalty_fix,s]
risk-adjusted value of waiting = Objective_fix - Objective_wait
```

Positive risk-adjusted value favors waiting; negative favors fixing.

## Market regime and historical replay

For an archived as-of date, the runtime loads only its checksum-verified feature
snapshot. It preserves p10/p25/p50/p75/p90, `BASELINE_WINNER`, research-only
use, dataset version, and DOI `10.17632/t76ckh2ygg.1`. An explicit mapping may
shift open-rate scenario direction by:

```text
clamp((PI_p50 / PI_current - 1) × sensitivity, ± configured cap)
```

Sensitivity defaults to zero. This is policy configuration, never route-rate
conversion. Realized index values may later be compared only as
`MARKET_DIRECTION / REGIME REPLAY`, not route-cost or savings evidence.

## Shocks, explanations, and impact

Six JSON overlays are available: `FUEL_SURGE`, `PORT_CONGESTION`,
`FREIGHT_SURGE`, `FREIGHT_DROP`, `SUPPLY_TIGHTNESS`, and
`CYCLONE_DISRUPTION`. Magnitudes are explicit assumptions and do not describe
current conditions. An overlay mutates only declared fields, reuses the seed,
creates a new fingerprint, reranks strategies, and reports decision change.

The compatibility identifier `CYCLONE_DISRUPTION` is presented as **Severe weather
disruption**: “Hypothetical stress scenario — not a weather forecast.” The
identifier, preset values and calculations are unchanged. It manually applies
operational delay/waiting/productivity assumptions; TideForge does not forecast
weather or cyclones. An authoritative external weather forecast could be a future
input, but the prototype has no such live feed.

Explanation factors derive deterministically from rankings, CVaR, open exposure,
Cost of Waiting and exclusions. Impact is labelled
`SCENARIO_ESTIMATED_IMPACT`, reports only within-scenario USD/waiting
differences, never claims verified savings, and never extrapolates nationally.

## TF-RC01 and limitations

TF-RC01 reuses the 75,000 MT synthetic vessel/economics inputs and installed
port/route lineage, with separately declared scenario commercial terms and
probabilities. Its feasibility remains `UNKNOWN`, so it is analytical only.
Every result says: **Prototype decision scenario — not an actual SAIL chartering
recommendation or verified savings claim.**

The engine does not model calibrated market dependence, multi-voyage inventory,
contractual laytime law, live weather, AIS, market liquidity, or execution.
Production use requires decision-safe enterprise/licensed inputs, approved
policy calibration, commercial cost-boundary review, and feasibility clearance.

## API

- `POST /v1/decisions/charter` evaluates a supplied request.
- `POST /v1/decisions/charter/shock` returns paired base and shocked decisions.
- `POST /v1/decisions/charter/historical-replay` attaches only an installed
  point-in-time research signal before evaluation.
- `GET /v1/reference-cases/tf-rc01/decision` recomputes the governed reference.
