# SeaCharter AI — Phase 3 Integration Layer (hardened)

Connects the frozen v7 ML forecast to downstream decision support.

## Inputs
`sea_charter_decision()` accepts an optional `distance_nm`. When omitted, the route-distance resolver reports provenance, prefers configured planning-route estimates for the demo lanes, and falls back to a planning-only great-circle estimate when no entry exists.

`cargo_type` is optional for generic ports but should be supplied for berth/terminal records with commodity restrictions.

## Outputs
The response includes:
- route distance + provenance
- frozen-v7 forecast
- current forecast-horizon timing bias
- vessel/route economics
- port geometry/evidence/booking states
- integrated bull/base/bear voyage-economics stress cases
- idle-vessel matches
- current market context
- explicit warnings about assumptions and operational approval

## Important limitations
- Current configured route distances are planning-geodesic estimates, not navigational sailing routes. They must be replaced by approved/operator route distances before operational use.

The current timing layer remains a forecast-horizon decision-support bias. A true historically backtested optimal entry-window optimizer requires the longer BDI history and modern-period validation.

## Forecast unit boundary
The frozen v7 predictor emits a log return over 10 published BDI sessions (the configured model horizon). The implied future index level is computed only as `current_index * exp(predicted_log_return)`. The raw log return is never used as a dollar freight rate.
