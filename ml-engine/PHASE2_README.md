# SeaCharter AI — Phase 2 Decision Engine (hardened)

Downstream decision support around the frozen v7 forecasting layer.

## Hardened behavior
- `config/ports.json` is the single source of truth for port/berth geometry and evidence.
- Port decisions expose `geometry_status`, `evidence_status`, `status`, and `booking_status` separately.
- `FEASIBLE` requires known required geometry and cargo compatibility to pass; unknown or approval-dependent conditions are `CONDITIONAL`; known hard violations are `INFEASIBLE`.
- Berth-level commodity restrictions are enforced when `cargo_type` is supplied. Unknown cargo type against a specialized berth remains `CONDITIONAL`.
- Voyage economics includes laden/ballast/repositioning fuel, waiting, OPEX, insurance, port/canal/other costs, optional carbon cost, gross profit, risk-adjusted profit, profit/tonne, profit/day and breakeven freight.
- Economics inputs are validated for finite, non-negative values and bounded percentages.
- Route distance resolution is provenance-aware: explicit operator input > configured planning-route table > same-port zero > great-circle planning fallback. Configured entries currently use planning-geodesic estimates and are not navigational distances.
- Configured planning-route entries and the great-circle fallback are explicitly labelled planning-only; approved navigational/sea-route distances must replace them before operational use.
- Idle matching includes repositioning and waiting OPEX exactly once.
- Risk stress testing translates forecast scenarios into voyage economics using a clearly labelled configurable **BDI-linked freight proxy**. It is not a route-freight forecast and not a probability model.

## Commercial boundary
All default commercial assumptions are illustrative. Replace them with approved freight assessments, bunker prices, port costs, OPEX, waiting-time and route-distance data before operational use.

## Forecast target semantics
The frozen v7 model predicts log return over **10 published BDI sessions**, not a dollar amount and not a literal 14-calendar-day target. Downstream code converts that return to an implied future index level only through `current_index * exp(log_return)`.

- Conditional vessel candidates remain visible to decision-support optimization, but `BOOKING_READY` remains a separate strict mode requiring explicitly flagged profiles.
