"""SYNTHETIC PIPELINE TEST INPUTS ONLY. No commercial data or actual vessel claims."""

from copy import deepcopy
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from domain.planning_inputs import ProcurementPlanRequest
from optimization.planning_evidence import PlanningCatalog
from tests.external_planning_samples import basis, procurement_request

NOW = "2026-06-01"
REVIEW = "2026-06-03"
ORIGIN = "SYNTHETIC-ORIGIN"
DEST = "SYNTHETIC-DESTINATION"


def evidence(**changes: Any) -> dict[str, Any]:
    return dict(
        reference="test://synthetic-planning-assumption",
        available_at="2026-05-01T00:00:00Z",
        valid_until="2027-01-01T00:00:00Z",
        quality="SYNTHETIC",
        operational_use=False,
        assumption=True,
        **changes,
    )


def commercial() -> dict[str, Any]:
    b = basis()
    for a in b["cost_scope"]["allocations"]:
        a["treatment"] = (
            "SEPARATE"
            if a["component"] in ("QUOTED_FREIGHT", "PORT", "BALLAST")
            else "INCLUDED_IN_FREIGHT"
        )
    return b


def vessel(cls: str = "PANAMAX", capacity: float = 100, **changes: Any) -> dict[str, Any]:
    return dict(
        vessel_id=cls,
        vessel_class=cls,
        kind="PLANNING_PROFILE",
        particulars={
            "id": str(uuid5(NAMESPACE_URL, cls)),
            "name": "SYNTHETIC " + cls,
            "size_class": cls,
            "deadweight_tonnes": capacity + 10,
            "loa_metres": 150,
            "beam_metres": 20,
            "draft_laden_metres": 8,
            "speed_laden_knots": 10,
        },
        usable_capacity_mt=capacity,
        noncargo_dwt_mt=10,
        loading_days=1,
        discharge_days=1,
        waiting_days=0,
        return_cycle_days=7,
        return_ballast_cost_usd=0,
        idle_usd_per_day=0,
        position={
            "location_id": ORIGIN,
            "observed_at": "2026-06-01T00:00:00Z",
            "commercially_available_from": NOW,
            "ballast_speed_knots": 10,
            "ballast_fuel_mt_per_day": 10,
            "bunker_usd_per_mt": 10,
            "evidence": evidence(),
        },
        evidence=evidence(),
        **changes,
    )


def request_dict() -> dict[str, Any]:
    p = procurement_request(
        mode="REFERENCE_DEMO",
        origin_location_id=ORIGIN,
        destination_location_id=DEST,
        total_cargo_quantity_mt=100.0,
        minimum_parcel_mt=10.0,
        maximum_parcel_mt=100.0,
        number_of_voyages=None,
        shipment_window_start="2026-06-05",
        shipment_window_end="2026-06-25",
        contract_horizon_end="2026-06-30",
        commercial_basis=commercial(),
    )
    return {
        "procurement": p.model_dump(mode="json"),
        "vessels": [vessel()],
        "alternative_routes": [
            {
                "origin_location_id": ORIGIN,
                "destination_location_id": DEST,
                "origin_berth_id": "TEST-1",
                "destination_berth_id": "TEST-1",
                "route_definition_version": "test-route-v1",
            }
        ],
        "loading_dates": ["2026-06-05", "2026-06-15"],
        "review_dates": [REVIEW],
        "quantity_step_mt": 50,
        "maximum_voyages": 2,
        "costs": [
            {
                "vessel_id": "PANAMAX",
                "origin_location_id": ORIGIN,
                "destination_location_id": DEST,
                "component": "PORT",
                "amount_usd": 100,
                "basis": "PER_VOYAGE",
                "evidence": evidence(),
            }
        ],
        "reference_rates": [
            {
                "vessel_class": "PANAMAX",
                "origin_location_id": ORIGIN,
                "destination_location_id": DEST,
                "fixing_date": d,
                "usd_per_mt": rate,
                "commercial_basis": commercial(),
                "evidence": evidence(),
            }
            for d, rate in [(NOW, 20), (REVIEW, 25)]
        ],
        "scenarios": {
            "seed": 260063,
            "count": 100,
            "variables": [],
            "deterministic_assumption": evidence(),
        },
        "policy": {"economic_tail_weight": 0.5, "monetized_tail_weight": 0, "evidence": evidence()},
    }


def request(**changes: Any) -> ProcurementPlanRequest:
    return ProcurementPlanRequest.model_validate({**request_dict(), **changes})


def catalog() -> PlanningCatalog:
    return PlanningCatalog.model_validate(
        {
            "version": "SYNTHETIC-TEST-ONLY",
            "ports": [
                {
                    "location_id": x,
                    "berth_id": "TEST-1",
                    "max_loa_m": 200,
                    "max_beam_m": 35,
                    "max_draft_m": 12,
                    "max_dwt_mt": 150,
                    "commodities": ["COKING_COAL"],
                    "equipment_compatible": True,
                    "handling_rate_mt_day": 100,
                    "conditions": [],
                    "evidence": evidence(),
                }
                for x in [ORIGIN, DEST]
            ],
            "distances": [
                {
                    "origin": ORIGIN,
                    "destination": DEST,
                    "distance_nm": 240,
                    "label": "SYNTHETIC_TEST_DISTANCE",
                    "provider": "SYNTHETIC",
                    "provider_version": "1",
                    "network_version": "TEST",
                    "evidence": evidence(),
                }
            ],
        }
    )


def offer(rate: float = 15, **changes: Any) -> dict[str, Any]:
    b = deepcopy(commercial())
    b["contract_type"] = "COA"
    return dict(
        offer_id="TEST-COA",
        structure="SHORT_TERM_COA",
        origin_location_id=ORIGIN,
        destination_location_id=DEST,
        vessel_classes=["PANAMAX"],
        horizon_start=NOW,
        horizon_end="2026-06-30",
        minimum_quantity_mt=50,
        maximum_quantity_mt=100,
        minimum_voyages=1,
        maximum_voyages=2,
        minimum_parcel_mt=50,
        maximum_parcel_mt=100,
        nomination_notice_days=1,
        nomination_rule="SUPPLIED_LOADING_SLOTS",
        price_fixed_fraction=1,
        fixed_rate_usd_per_mt=rate,
        capacity_assured_fraction=1,
        cancellation_usd_per_mt=0,
        shortfall_usd_per_mt=0,
        flexibility="Supplied test loading dates only",
        commercial_basis=b,
        evidence=evidence(),
        **changes,
    )
