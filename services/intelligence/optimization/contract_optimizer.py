"""Contract allocations on a fixed feasible voyage schedule; no future adaptive oracle."""

from collections.abc import Iterator
from itertools import product

from domain.planning_inputs import ContractOffer, ProcurementPlanRequest
from domain.planning_results import VoyagePlan
from optimization.schedule_optimizer import SearchBudget


def usable_offer(offer: ContractOffer, r: ProcurementPlanRequest) -> bool:
    base = r.procurement.commercial_basis
    other = offer.commercial_basis
    return (
        offer.complete()
        and offer.evidence.usable(r.procurement)
        and other.contract_type.value == "COA"
        and (
            base.rate_basis_id,
            base.gross_or_net,
            base.commission_status,
            base.cost_scope.comparison_key(),
        )
        == (
            other.rate_basis_id,
            other.gross_or_net,
            other.commission_status,
            other.cost_scope.comparison_key(),
        )
    )


def contract_allocations(
    r: ProcurementPlanRequest, schedule: tuple[VoyagePlan, ...], budget: SearchBudget
) -> Iterator[tuple[VoyagePlan, ...]]:
    offers = {o.offer_id: o for o in r.offers if usable_offer(o, r)}
    choices = []
    now = r.procurement.as_of.date()
    for voyage in schedule:
        variants = []
        for fraction in sorted(set(r.spot_fixation_fractions)):
            dates = (
                (now,)
                if fraction == 1
                else tuple(d for d in r.review_dates if d <= voyage.loading_date)
            )
            for review in dates:
                variants.append(
                    voyage.model_copy(
                        update={"price_fixed_fraction": fraction, "spot_review_date": review}
                    )
                )
        for offer in sorted(offers.values(), key=lambda x: x.offer_id):
            if (
                voyage.vessel_class not in offer.vessel_classes
                or voyage.route.origin_location_id != offer.origin_location_id
                or voyage.route.destination_location_id != offer.destination_location_id
                or not offer.horizon_start
                <= voyage.loading_date
                <= voyage.arrival_date
                <= offer.horizon_end
                or (voyage.loading_date - now).days < (offer.nomination_notice_days or 0)
            ):
                continue
            # Whole voyage commercial nomination. Partial coverage arises across voyages.
            if not (
                float(offer.minimum_parcel_mt or 0)
                <= voyage.cargo_mt
                <= float(offer.maximum_parcel_mt or 0)
            ):
                continue
            for review in (
                (now,)
                if offer.price_fixed_fraction == 1
                else tuple(d for d in (now, *r.review_dates) if d <= voyage.loading_date)
            ):
                variants.append(
                    voyage.model_copy(
                        update={
                            "contract_offer_id": offer.offer_id,
                            "contract_quantity_mt": voyage.cargo_mt,
                            "price_fixed_fraction": offer.price_fixed_fraction,
                            "capacity_coverage_fraction": offer.capacity_assured_fraction,
                            "spot_review_date": review,
                        }
                    )
                )
        choices.append(variants)
    for allocation in product(*choices):
        budget.check(evaluation=True)
        valid = True
        for offer_id in {v.contract_offer_id for v in allocation if v.contract_offer_id}:
            offer = offers[offer_id]
            used = [v for v in allocation if v.contract_offer_id == offer_id]
            quantity = sum(v.contract_quantity_mt for v in used)
            if not (
                float(offer.minimum_quantity_mt or 0)
                <= quantity
                <= float(offer.maximum_quantity_mt or 0)
                and (offer.minimum_voyages or 0) <= len(used) <= (offer.maximum_voyages or 0)
            ):
                valid = False
                break
        if valid:
            yield allocation
