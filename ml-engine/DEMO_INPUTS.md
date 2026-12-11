# Demo inputs and operational boundary

The package's economic defaults are intentionally illustrative. For a realistic run, supply approved freight rate, bunker price, port cost, OPEX, distance and waiting-time inputs.

The port layer now distinguishes numerical feasibility from confidence/booking readiness. A `FEASIBLE` row means the supplied geometry/cargo constraints pass; it does **not** mean a terminal has issued a booking approval. `FEASIBLE` means every required geometric constraint is known and passes. `CONDITIONAL` means no known constraint fails but one or more required constraints still need terminal/vessel/UKC vetting. `INFEASIBLE` means a known hard constraint fails. `booking_status=BOOKING_READY` is reserved for port/berth records explicitly marked `booking_ready=true`; current supplied profiles are not marked booking-ready. Lower-confidence or review-required feasible rows use `OPERATOR_REVIEW`.

The included 2026 BDI snapshot is context only. It is not used to retrain the frozen v7 artifact. The longer BDI history supplied later can be used for a new retraining/modern-period validation cycle.
