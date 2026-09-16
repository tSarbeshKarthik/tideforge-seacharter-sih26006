# External freight procurement planning — methodology 2.0

## Status and boundary

The external backend constructs vessel/route alternatives, enumerates cargo and contract
schedules, evaluates them on common joint futures and returns a typed recommendation or
explicit blockers. **No approved real commercial route-rate model is installed. Normal
operational recommendations therefore remain unavailable.** Synthetic pipeline validation
is not market validation, a SAIL instruction, realized savings or booking clearance.

This is an additive path. `decision/engine.py`, TF-RC01, H14, v6.4, v8, reference shocks,
weather interpretation and index units are unchanged. UI, deployment and durable governance
integration belong to the next prompt.

```text
PROCUREMENT REQUIREMENT
→ RATE / EVIDENCE READINESS
→ VESSEL CANDIDATES
→ PORT FEASIBILITY
→ VOYAGE / POSITIONING ECONOMICS
→ JOINT FUTURES
→ MULTI-VOYAGE OPTIMIZATION
→ FIX / WAIT / PARTIAL + CONTRACT + VESSEL
→ EXPLANATION
→ HUMAN DECISION
```

## Inputs, evidence and scope

`ProcurementPlanRequest` wraps the existing Phase 1 `ProcurementRequest`. It adds actual
vessel particulars or explicitly governed planning profiles, optional routes/berths,
loading dates, review dates, a cargo quantity step, cost lines, COA offers, optional demand/
inventory, a scenario specification and a versioned risk policy. Operators provide facts
and admissible choices; the server constructs and ranks alternatives. Pre-ranked candidates
and caller-selected winners are not accepted.

Evidence carries an available-at timestamp, validity end, provenance quality, operational
use permission and assumption flag. Expired, future and unknown evidence cannot provide a
usable input. Operational mode rejects planning profiles and synthetic inputs. Actual
vessel particulars also need decision-safe provenance; Phase 1 operator evidence checks
remain active. Schema validation cannot establish whether a source assertion is truthful:
a trusted administrator must validate operational evidence before installation/use.

The catalogue uses `TIDEFORGE_PLANNING_EVIDENCE` only when explicitly configured. It is a
bounded, typed local JSON `PlanningCatalog`, not an HTTP upload or raw commercial dataset.
It can hold versioned distance and port evidence with provenance. Test catalogue entries
are synthetic, located only in test factories, and never installed. Real port constraint
entries require AUTHORITATIVE provenance in operational mode. Existing port adapters take
precedence for DBCT, Paradip and Visakhapatnam; an override cannot erase DBCT UNKNOWN.

Country and port names remain separate from operational evidence. Australia, United States,
Mozambique, Russia, Indonesia, Paradip, Vizag, Gangavaram, Gopalpur, Dhamra, Sagar, Sandheads
and Haldia remain representable through the existing geography catalogue. Unsupported
locations retain UNKNOWN/EVIDENCE_REQUIRED. A name supplies no coordinates, limits or
handling rates. Route results retain their analytical, non-navigational disclaimer and
provider identity. Missing validated endpoints produce null distance. No geodesic fallback.
Installed source snapshots and endpoint evidence cannot postdate the planning as-of time.

## Candidate construction and feasibility

Candidates are the deterministic cross product of permitted classes, supplied vessels,
route/berth choices and supplied alternative starting positions. Missing berth selections expand
to the installed berth identities; unsupported ports retain a null berth. Candidate construction
is bounded to 4,096 alternatives and caches repeated route/physical feasibility calculations. All four required classes
are supported. A missing vessel produces an INPUT_REQUIRED candidate, not a class-average
ship. A deterministic internal identifier is generated if a vessel record lacks one;
no IMO is invented. A real IMO cannot be assigned to a planning profile.

Usable parcel capacity must be explicitly supplied. DWT cannot substitute for it. Where
DWT is supplied, an explicit noncargo allowance must reconcile with cargo capacity. Supplied
cubic capacity requires supplied stowage factor; a supplied draft-limited cargo cap can
further reduce capacity. Procurement parcel bounds also apply. Candidate parcel summaries
show the minimum voyage count, unused capacity and efficiency; the joint schedule can
combine vessels whose individual fleet capacity would be insufficient.

Existing deterministic port engines are reused. Additional governed port records check
LOA, beam, laden draft, DWT, commodity, equipment and handling-rate presence. REJECTED
candidates never enter search. UNKNOWN and CONDITIONAL cannot produce an operational
recommendation. They can enter a reference/research comparison only under an explicit
unresolved-evidence penalty policy; conditions and blockers remain visible.

FEASIBLE means analytical compatibility. The output always sets `booking_clearance=false`.

## Positioning, availability and idle time

A position requires a timestamp and evidence. A position alone never proves commercial
availability: `commercially_available_from` is independent and mandatory for scheduling.
Ballast uses the existing route provider or explicitly governed local distance, supplied
speed, supplied fuel consumption and supplied bunker price. Derived ballast cost is fuel
cost; separately allocated hire is accounted by the economics layer. No fuel or speed is
looked up from vessel class. Known same-location positioning has zero movement, a derived
zero rather than an imputed missing value.

Only supplied commitments are considered. Overlapping commitments forbid a voyage, and a
post-commitment location mismatch requires a new positioning input. Absence of a commitment
never creates availability. Supplied alternative positions can be compared, but alternatives
cannot duplicate the same vessel or change its starting-position assumption mid-schedule.
No backhaul, employment revenue or cargo opportunity is invented; alternative employment
is INPUT_REQUIRED.

Idle days are gaps between supplied commercial availability/previous cycle end and the
next loading date. Scenario delays reduce idle gaps or propagate into the next voyage.
Repeated vessel use requires a supplied return cycle and the same loading route/profile.
The cycle must be at least the outbound turnaround. Arbitrary multi-port vessel itineraries
and inferred return voyages are not silently generated.

## Commercial cost partition

The Phase 1 cost perspective and full allocation partition govern each calculation:
CHARTERER, OWNER_OPERATOR or WHOLE_SYSTEM_ANALYTICAL. Results list separate, embedded,
excluded, assumed and unresolved components. Explicit cost lines support USD per voyage,
USD per tonne or USD per day. All currencies are already USD; no implicit FX conversion.

Owner-side fuel/hire/ballast embedded in freight are never added again. Supplying a separate
line for an embedded/excluded component blocks comparison as ambiguous/double counted.
Missing material separate cost lines leave total cost incomplete. Quoted freight is the
approved forecast/reference rate times nominated quantity, never the TF-RC01 operating cost.

Initial positioning fuel is charged once per vessel when BALLAST is separately allocated.
A supplied return cycle additionally requires explicit return-ballast cost for each cycle;
missing return cost is not zero. Separate daily hire uses the supplied cycle (or outbound
turnaround for a one-way voyage), plus initial ballast time. Separately accounted idle hire
requires a supplied daily idle basis. Waiting costs use supplied waiting days and a stated
cost basis; daily lines respond to scenario duration changes. Fixed per-voyage quotes remain
fixed under duration changes. Bunker scenarios multiply separately accounted bunker/ballast
costs; embedded owner costs are not added to charterer economics.

Contract shortfall charges, when separately allocated, enter economic cost for contracted
quantity not delivered. No cancellation is optimized in v2; cancellation terms are retained
and required for commercial completeness. Optional policy consequences for shortage/lateness
are recorded separately as monetized loss. Avoid supplying policy consequences that duplicate
an economic contractual charge; policy ownership remains an explicit operator assumption.

## Forecast consumption and market entry

Every evaluated voyage calls the Prompt-2 runtime at the original planning as-of time, using
its actual parcel, route, class, commercial basis, loading date and one explicit fixing date.
Each future review is a separate request. An unsupported horizon is unavailable; no rate
extrapolation or index conversion occurs. An explicit synthetic rate table is allowed only
in REFERENCE_DEMO/RESEARCH_ANALYSIS and remains test evidence, not a registered model.

Full fix, partial fix and future repeated-SPOT benchmarks are constructed. Future benchmarks
require supplied review dates and supported rate requests. Their absence is not replaced by
an invented review date. Fixation uses the current forecast as an analytical procurement-rate
input; it is not a binding executable broker quote. Human review/market confirmation remains
necessary even when all analytical gates pass.

**Non-anticipativity:** each complete allocation, review date and fixation fraction is chosen
before seeing scenario outcomes. WAIT is an open-loop commitment to the supplied review date;
it does not take a scenario-wise minimum of future prices. Future realized rates settle that
committed action. No perfect-information oracle or adaptive future policy is presented as an
implementable policy. This deliberately conservative version can be extended with validated
information-state policies later.

## Real COA representation

SHORT_TERM_COA and MEDIUM_TERM_COA offers carry horizon, quantity/voyage/parcel bounds,
nomination notice and loading-slot rule, fixed fraction/rate, floating pricing formula,
capacity assurance, flexibility and cancellation/shortfall terms. Missing terms exclude the
offer with reasons. Commercial cost scope must match the SPOT comparison.

Supported floating formula: the scoped route-fixture forecast times an explicit multiplier
plus an explicit USD/MT spread. PI/HSI/SI/CI cannot enter this formula. One voyage has one
contract nomination; partial contractual coverage is formed across voyages, not by pretending
that an indivisible offer can be split inside a voyage. Multiple supplied COAs may coexist.

Three independent outputs are quantity-weighted:

- Price fixation: fixed-price quantity / total nominated quantity.
- Capacity coverage: contract-assured quantity / total nominated quantity.
- Residual SPOT exposure: quantity outside COA nominations / total nominated quantity.

Floating COA quantity is not SPOT quantity. Full COA capacity can have zero price fixation.
Capacity assurance shields its declared fraction from the configured *commercial availability*
shock; weather/productivity/delay shocks still affect it. This is an explicit scenario model,
not a claim that a COA eliminates operational failure.

## Cargo, inventory and finite search

The search enumerates supplied loading dates, vessel/route candidates, quantity-step multiples
plus a final exact residual, and per-voyage contract/fixation/review choices. Quantity is
conserved exactly within numerical tolerance; each voyage obeys parcel bounds. It checks
minimum/maximum voyage counts, commercial availability, commitments, no simultaneous use of
a physical vessel, cycle times, loading windows, arrival deadlines, contract horizons,
nomination rules and aggregate offer bounds.

`CargoSchedule` supports period demand, optional starting stock, minimum inventory and maximum
storage. Existing Phase 1 daily-consumption inventory can also be evaluated. Without inventory,
the system schedules shipment obligations; it never assumes a stock level. Deliveries must
satisfy cumulative obligations. Storage is checked conservatively before same-day consumption.
Scenario demand/delays produce separate shortage, lateness and storage-violation metrics and
explicit configured probability/frequency limits.

Enumeration is exact **only on the declared finite grid**, not over arbitrary dates, quantities
or unspecified vessel profiles. Default search bounds are 10,000 visited states, 10,000 evaluated
allocations and 30 seconds. Configured hard maxima are 100,000 states/evaluations, 120 seconds,
12 voyages, 30 loading dates, 20 supplied vessels and a 730-day horizon. Limits or timeout return
null recommendation and null optimality gap, never an incomplete-search winner. A completed
search returns OPTIMAL_ON_DECLARED_GRID with gap zero. No MILP solver is introduced.

Ranking is deterministic by objective then semantic alternative ID. The response retains the
best 100 alternatives and up to 200 rejection details; solver counts disclose the full search.

## Joint futures and risk methodology

`external-joint-2.0` samples explicitly configured finite distributions for freight multiplier,
bunker multiplier, additional waiting, productivity multiplier, commercial availability,
delay, demand multiplier and disruption. Distribution values/probabilities, validity dates,
route scope, evidence and calibration labels are returned in the scenario configuration.
Unconfigured dimensions stay at the supplied deterministic baseline; zero additional shock
is an explicit model convention, not a fabricated observation.

Variables in one dependence group share uniform quantiles; different named groups have
independent uniforms. Alternatives share every draw. This records the dependence assumption
instead of inventing correlations. Ambiguous overlapping variables are rejected. Seed/count
and a semantic draw fingerprint make the scenario run reproducible.

CALIBRATED requires non-synthetic, non-assumption evidence for every configured variable
**and separate evidence for the joint dependence calibration**. Calibrated marginals alone
do not establish calibrated joint probabilities. Otherwise outputs are
ASSUMPTION_OR_STRESS; their probabilities are scenario frequencies, not calibrated real-world
probabilities. A point forecast or two quantiles never silently become a full normal distribution.
Default count is 5,000, configurable from 20 to 20,000. Half-sample diagnostics report expected
cost/CVaR relative changes and full-objective winner stability. They do not prove convergence
or claim 5,000 is universally sufficient.

For sample cost vector C, empirical CVaR95 is the exact worst-5% mean, with fractional boundary
mass when 0.05 × sample count is noninteger. Monetary consequences require explicit rates:

```text
L = C + shortage_mt × shortage_USD_per_mt + late_tonne_days × late_USD_per_mt_day
objective = E[C]
          + economic_tail_weight × (CVaR95(C) − E[C])
          + E[L − C]                                      [if configured]
          + monetized_tail_weight × (CVaR95(L) − E[L])     [if configured]
          + unresolved_count × explicit_research_penalty
```

Economic-cost CVaR and monetized-loss CVaR are distinct fields. Missing penalty assumptions
leave monetized metrics null. All weights and components are exposed; this policy does not
silently reuse v1 risk preferences. Expected unit cost divides expected economic cost by
expected delivered quantity and remains null when expected delivery is zero.

## Explanations and break-even

Deterministic explanations identify vessel/route choices, timing, contract, price/capacity
coverage, cost/tail components, rejected candidates and evidence blockers. No LLM participates.
Break-even diagnostics report the uniform economic-cost reduction needed for another plan to
tie the winner, holding schedules, quantities, scenario probabilities and consequences fixed.
For a fixed-price COA winner versus a SPOT alternative, they additionally report the maximum
uniform fixed-COA premium per contracted fixed tonne before that pair ties. These are local
counterfactuals; no vessel availability/congestion threshold is fabricated without a supported
counterfactual model.

## APIs and contracts

- `POST /v1/planning/procurement-plan`: integrated typed result.
- `POST /v1/planning/vessel-candidates`: unranked evidence/feasibility candidates.
- `POST /v1/planning/contract-comparison`: integrated result with explicit fixation distinction.
- `POST /v1/planning/scenario-analysis`: rerun the supplied scenario configuration through the
  same complete planner. A comparison uses the same seed; no reference shock is changed.

Python inputs/results are in `domain/planning_inputs.py` and `domain/planning_results.py`.
TypeScript wire types are generated from those Pydantic schemas, including shared Phase 1/2
contracts under collision-free `Planner` prefixes and exported public planning aliases.
Run `python -m scripts.generate_planning_types --check` to detect contract drift.

Results include request/input fingerprints, model forecast evidence, catalogue/scenario identity,
policy, schedule, alternatives, conditions and explanations. They are ready for persistence by
the next governance/UI phase. This prompt does not deploy or add a durable ledger service.

## Validation and remaining operational inputs

The synthetic tests exercise four classes, multi-route selection, port rejection, SPOT/COA/
partial coverage/WAIT wins, inventory timing, ballast economics, non-anticipativity, exact small
case search, timeout, rights, model absence, corruption, TypeScript consistency and risk variants.
All fixtures and profiles in these tests are **SYNTHETIC PIPELINE VALIDATION ONLY**.

Operational use still requires genuine rights-cleared fixtures and an approved route-rate model,
actual sourced vessels and commercial availability, authoritative port evidence, validated route
endpoints, complete cost scope/amounts, real offers/nomination terms and governed uncertainty.
Unknown evidence leaves recommendation null or explicitly planning-only; no fallback to TF-RC01.
