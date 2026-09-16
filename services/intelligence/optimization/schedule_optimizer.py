"""Exact bounded enumeration on declared dates and cargo grid. No perfect foresight."""

import math
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta

from domain.planning_inputs import DemandPeriod, ProcurementPlanRequest
from domain.planning_results import VesselCandidate, VoyagePlan


class SearchLimitError(RuntimeError):
    pass


@dataclass
class SearchBudget:
    maximum_states: int
    maximum_evaluations: int
    deadline: float
    states: int = 0
    evaluations: int = 0

    def check(self, evaluation: bool = False) -> None:
        if time.monotonic() >= self.deadline:
            raise SearchLimitError("TIMEOUT")
        if evaluation:
            self.evaluations += 1
        else:
            self.states += 1
        if self.states > self.maximum_states or self.evaluations > self.maximum_evaluations:
            raise SearchLimitError("LIMIT_REACHED")


def demand_spec(
    r: ProcurementPlanRequest,
) -> tuple[tuple[DemandPeriod, ...], float | None, float | None, float | None]:
    if r.cargo_schedule:
        s = r.cargo_schedule
        return (
            tuple(sorted(s.periods, key=lambda p: p.due_date)),
            s.initial_inventory_mt,
            s.minimum_inventory_mt,
            s.maximum_inventory_mt,
        )
    p = r.procurement
    if p.inventory_requirements:
        inv = p.inventory_requirements
        elapsed = (p.as_of.date() - inv.measured_at.date()).days
        initial = inv.current_stock_mt - elapsed * inv.daily_consumption_mt
        periods = tuple(
            DemandPeriod(
                due_date=p.as_of.date() + timedelta(days=i), quantity_mt=inv.daily_consumption_mt
            )
            for i in range(1, (p.contract_horizon_end - p.as_of.date()).days + 1)
            if inv.daily_consumption_mt > 0
        )
        return periods, initial, inv.minimum_stock_mt, None
    requirements = list(p.delivery_requirements or ())
    result = [DemandPeriod(due_date=x.delivery_by, quantity_mt=x.quantity_mt) for x in requirements]
    residual = p.total_cargo_quantity_mt - sum(x.quantity_mt for x in result)
    if residual > 1e-8:
        existing = next(
            (i for i, x in enumerate(result) if x.due_date == p.shipment_window_end), None
        )
        if existing is None:
            result.append(DemandPeriod(due_date=p.shipment_window_end, quantity_mt=residual))
        else:
            result[existing] = DemandPeriod(
                due_date=p.shipment_window_end, quantity_mt=result[existing].quantity_mt + residual
            )
    return tuple(sorted(result, key=lambda x: x.due_date)), None, None, None


def satisfies_demand(r: ProcurementPlanRequest, voyages: tuple[VoyagePlan, ...]) -> bool:
    periods, initial, minimum, maximum = demand_spec(r)
    if initial is not None and (
        initial < (minimum or 0) or (maximum is not None and initial > maximum)
    ):
        return False
    days = sorted({x.due_date for x in periods} | {v.arrival_date for v in voyages})
    for day in days:
        delivered = sum(v.cargo_mt for v in voyages if v.arrival_date <= day)
        consumed = sum(x.quantity_mt for x in periods if x.due_date <= day)
        stock = (initial or 0) + delivered - consumed
        if stock < (minimum or 0) - 1e-7:
            return False
        # Conservative storage check before same-day consumption.
        if maximum is not None:
            before = (
                (initial or 0) + delivered - sum(x.quantity_mt for x in periods if x.due_date < day)
            )
            if before > maximum + 1e-7:
                return False
    return True


def enumerate_schedules(
    r: ProcurementPlanRequest, candidates: tuple[VesselCandidate, ...], budget: SearchBudget
) -> Iterator[tuple[VoyagePlan, ...]]:
    p = r.procurement
    allowed = []
    for c in candidates:
        if c.feasibility.status == "REJECTED" or c.parcel.usable_capacity_mt is None:
            continue
        hard = [
            x
            for x in c.blocked_reasons
            if x not in ("FEASIBILITY_UNKNOWN", "FEASIBILITY_CONDITIONAL", "PARCEL_VOYAGE_LIMIT")
        ]
        if hard:
            continue
        if c.feasibility.status != "FEASIBLE" and (
            p.mode == "OPERATIONAL_DECISION_SUPPORT" or not r.policy.allow_unresolved_research
        ):
            continue
        if c.vessel_id and c.turnaround_days is not None and c.positioning.available_at_loading:
            allowed.append(c)
    slots = sorted(
        [(d, c) for d in r.loading_dates for c in allowed], key=lambda x: (x[0], x[1].candidate_id)
    )
    max_count = min(
        r.maximum_voyages, p.number_of_voyages.maximum if p.number_of_voyages else r.maximum_voyages
    )
    min_count = p.number_of_voyages.minimum if p.number_of_voyages else 1
    vessels = {v.vessel_id: v for v in r.vessels}

    def walk(
        start: int, remaining: float, plan: tuple[VoyagePlan, ...]
    ) -> Iterator[tuple[VoyagePlan, ...]]:
        budget.check()
        if remaining <= 1e-7:
            if len(plan) >= min_count and satisfies_demand(r, plan):
                yield plan
            return
        if len(plan) >= max_count:
            return
        for i in range(start, len(slots)):
            day, c = slots[i]
            assert c.vessel_id and c.turnaround_days is not None and c.parcel.usable_capacity_mt
            v = vessels[c.vessel_id]
            if c.positioning.available_at_loading and day < c.positioning.available_at_loading:
                continue
            earlier = [x for x in plan if x.vessel_id == c.vessel_id]
            # Repeat use requires a supplied cycle returning to the same loading point/profile.
            if earlier and (
                v.return_cycle_days is None
                or earlier[-1].candidate_id != c.candidate_id
                or day < earlier[-1].cycle_end
            ):
                continue
            if v.return_cycle_days is not None and v.return_cycle_days < c.turnaround_days:
                continue
            arrival = day + timedelta(days=math.ceil(c.turnaround_days))
            cycle = day + timedelta(days=math.ceil(v.return_cycle_days or c.turnaround_days))
            if arrival > p.contract_horizon_end:
                continue
            if any(day < k.end and cycle > k.start for k in v.commitments):
                continue
            if any(
                k.end <= day
                and k.end >= p.as_of.date()
                and k.location_after != c.route.origin_location_id
                for k in v.commitments
            ):
                continue  # A new evidenced post-commitment positioning plan is required.
            capacity = min(c.parcel.usable_capacity_mt, remaining)
            steps = math.floor(capacity / r.quantity_step_mt)
            if steps > budget.maximum_states:
                raise SearchLimitError("LIMIT_REACHED")
            quantities = {r.quantity_step_mt * k for k in range(1, steps + 1)}
            if remaining <= capacity + 1e-7:
                quantities.add(remaining)
            for quantity in sorted(quantities, reverse=True):
                if p.minimum_parcel_mt and quantity < p.minimum_parcel_mt - 1e-7:
                    continue
                idle_start = (
                    earlier[-1].cycle_end if earlier else c.positioning.available_at_loading
                )
                assert idle_start is not None
                plan_voyage = VoyagePlan(
                    voyage_id=f"V{len(plan) + 1}",
                    candidate_id=c.candidate_id,
                    vessel_id=c.vessel_id,
                    vessel_class=c.vessel_class,
                    route=c.route,
                    cargo_mt=quantity,
                    loading_date=day,
                    arrival_date=arrival,
                    cycle_end=cycle,
                    spot_review_date=p.as_of.date(),
                    waiting_days=c.waiting_days or 0,
                    idle_days=float((day - idle_start).days),
                )
                yield from walk(i + 1, remaining - quantity, (*plan, plan_voyage))

    yield from walk(0, p.total_cargo_quantity_mt, ())
