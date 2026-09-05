# Voyage economics methodology

## Phase D1/D2 boundary

Phase D1 calculates a transparent physical timeline and an **implied voyage
economic cost** from explicitly supplied inputs. It performs no market-price
prediction, freight forecasting, charter optimization, route selection, or
contractual laytime calculation. Phase D2 can supply a reproducible analytical
route distance through the separate maritime-routing boundary; the economics
engine still performs no routing itself.

An implied operating cost is not a quoted voyage-charter rate, fixture rate,
Baltic assessment, or forecast market freight rate. A supplied market
observation is preserved separately and never relabelled as calculated cost.

## Equations and units

Sea distance is supplied in nautical miles and speed in knots, where one knot is
one nautical mile per hour:

```text
sea days = nautical miles [declared distance basis] / knots / 24
loading days = parcel metric tonnes / loading metric tonnes per hour / 24
discharge days = parcel metric tonnes / discharge metric tonnes per hour / 24
total days = ballast + laden + loading + discharge + explicit waiting
```

Loading, discharge, and other waiting remain separate. Decimal arithmetic is
used without aggressive display rounding.

Distances must declare whether they are a maritime route, maritime-route
approximation, or geodesic approximation. A geodesic distance is never silently
treated as sailing distance. Phase D2 implements `MaritimeDistanceProvider`
with a checksum-pinned SCGraph/Marnet analytical route. Only a resolved result
can cross the adapter into economics, where the basis remains
`MARITIME_ROUTE_APPROXIMATION`, the route fingerprint becomes the input
reference, and route provenance becomes a matching assumption-ledger entry.
The timeline calculation method includes that distance basis explicitly.

See `docs/methodology/maritime-routing.md` for graph, coordinate, snapping,
validation, and failure semantics. The route is not a navigational passage plan
and is never silently upgraded to `MARITIME_ROUTE`.

## Fuel model

Consumption rates are supplied for a specific vessel and operating mode:
ballast sailing, laden sailing, port idle, and port working. Each mode may use
VLSFO, MGO/MDO, or a named other grade. TideForge never infers consumption from
vessel class. The legacy aggregate `Vessel.fuel_consumption_mt_per_day` field is
not used by this engine; only the explicit mode-specific profile drives fuel
calculations.

```text
fuel quantity = activity days * consumption metric tonnes/day
fuel cost = fuel quantity * bunker currency/metric tonne
```

Bunker prices carry currency, unit, as-of timestamp, provenance, and an input
reference. Prices later than the calculation as-of are rejected.

## Hire and charter structures

The contract distinguishes voyage charter, time charter, contract of
affreightment (COA), and unknown structure. Time-charter hire is calculated only
from an explicit daily hire and an explicit days method:

```text
hire cost = daily hire * applicable charter days
```

Applicable days can be an explicit contract period, derived total voyage, or
derived voyage excluding ballast. Ballast inclusion is therefore never chosen
silently. COA context records agreement/voyage identity only; D1 invents no COA
discounts or multi-voyage terms.

## Cost boundary and completeness

Cost lines retain amount, currency, direction, category, calculation method,
input references, and provenance. Sections cover origin port, destination port,
transit, commercial adjustments, and other explicit costs. Port dues, berth,
pilotage, towage, agency, stevedoring, canal/transit, demurrage, and despatch are
externally supplied—not tariff lookups.

An empty section is zero only when `explicit_zero_confirmed=true` and its
coverage is `COMPLETE`. Otherwise missing is unknown, never zero. Demurrage is a
charge and despatch is a separate credit. Contractual laytime and entitlement
calculation belong to a future specialist module.

- `COMPLETE`: every applicable timeline, fuel, hire, and cost-section input is
  sufficiently known; total and cost per delivered tonne may be reported.
- `PARTIAL`: known lines form a labelled subtotal, but missing inputs suppress
  total and cost per tonne.
- `UNRESOLVED`: no usable cost structure exists, the known subtotal is invalid,
  or physical feasibility is rejected.

The denominator is explicitly either parcel tonnage or supplied delivered
tonnage. D1 performs no implicit foreign-exchange conversion; all monetary
inputs must already share the request currency.

## Assumptions, provenance, and feasibility

Every numeric input references an assumption-ledger entry classified as
authoritative, observed, user supplied, model estimated, scenario, synthetic,
or unknown. External datum provenance and computed cost-line lineage remain in
the result. Synthetic scenarios remain visible and cannot be marked executable.

Feasibility is aggregated conservatively. `REJECTED` suppresses a total and
produces `UNRESOLVED`; `CONDITIONAL` and `UNKNOWN` remain visible and never become
`FEASIBLE`. A numerically complete conditional scenario can be analyzed but is
not marked executable. Port/terminal authorities retain operational authority.

## TF-RC01 and known limitations

The installed DBCT/Hay Point and Paradip references provide identities and
feasibility evidence for future TF-RC01 requests. DBCT published shiploader
equipment rates are not guaranteed expected productivity and are not injected
automatically. D2 adds a qualified 4,919.489737383106911447084233 NM open-source
maritime-route approximation; its Hay Point endpoint snaps approximately 41.48
NM to the graph and therefore carries a manual-review warning. It adds no
vessel, consumption profile, bunker price, port tariff, market rate, or
completed TF-RC01 economics.

Future work may explicitly normalize a time-charter assessment to voyage
economics using duration, bunkers, port costs, cargo quantity, and stated
commercial assumptions. There is no universal `$ / day` to `$ / tonne`
conversion. Optimization may later consume complete, feasibility-qualified
economics results, but this engine never makes FIX/WAIT/PARTIAL_FIX decisions.
