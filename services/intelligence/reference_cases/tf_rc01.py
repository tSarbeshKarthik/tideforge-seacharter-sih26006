"""Feasibility-first execution for the synthetic TF-RC01 base case."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from domain.enums import Currency, FeasibilityStatus, VesselSizeClass
from domain.freight_forecasting import (
    FreightLocationReference,
    FreightRoute,
    LocationType,
    RouteDefinitionType,
)
from domain.maritime_routes import MaritimeRouteResult
from domain.port_reference import VesselBerthFeasibilityRequest
from domain.reference_cases import (
    FeasibilityGate,
    ReferenceScenarioStatus,
    SyntheticContentSummary,
    TfRc01ReferenceCaseResult,
    TfRc01ScenarioInput,
)
from domain.terminal_reference import DbctVesselCompatibilityRequest
from domain.voyage_economics import (
    FeasibilityAssessmentReference,
    SeaLegInput,
    VoyageCharterStructure,
    VoyageEconomicsRequest,
    VoyageLocation,
)
from feasibility import assess_dbct_vessel_compatibility, assess_vessel_berth
from ports import load_dbct_snapshot, load_snapshot
from voyage import calculate_voyage_economics

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_INPUT_PATH = (
    REPOSITORY_ROOT / "data" / "reference" / "scenarios" / "tf-rc01-base-v1-input.json"
)
DEFAULT_RESULT_PATH = (
    REPOSITORY_ROOT / "data" / "reference" / "scenarios" / "tf-rc01-base-v1-result.json"
)


def _load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _aggregate_status(*statuses: FeasibilityStatus) -> FeasibilityStatus:
    precedence = {
        FeasibilityStatus.FEASIBLE: 0,
        FeasibilityStatus.CONDITIONAL: 1,
        FeasibilityStatus.UNKNOWN: 2,
        FeasibilityStatus.REJECTED: 3,
    }
    return max(statuses, key=precedence.__getitem__)


def _freight_route(route: MaritimeRouteResult, scenario: TfRc01ScenarioInput) -> FreightRoute:
    return FreightRoute(
        route_id=route.route_id,
        name="DBCT / Hay Point to Paradip TF-RC01 analytical route",
        definition_type=RouteDefinitionType.INTERNAL_REFERENCE,
        origin=FreightLocationReference(
            location_id=route.origin.reference.location_id,
            name=route.origin.reference.name,
            location_type=LocationType.PORT,
            country_iso2="AU",
        ),
        destination=FreightLocationReference(
            location_id=route.destination.reference.location_id,
            name=route.destination.reference.name,
            location_type=LocationType.PORT,
            country_iso2="IN",
        ),
        commodities=(scenario.commodity,),
        vessel_classes=(VesselSizeClass.PANAMAX,),
        is_commercial_benchmark=False,
        notes=route.navigational_disclaimer,
        provenance=route.provenance,
    )


def run_tf_rc01(
    input_path: Path = DEFAULT_INPUT_PATH,
    *,
    route_path: Path | None = None,
    dbct_snapshot_path: Path | None = None,
    paradip_snapshot_path: Path | None = None,
) -> TfRc01ReferenceCaseResult:
    """Run authoritative feasibility first, then analytical economics if not rejected."""
    scenario = TfRc01ScenarioInput.model_validate(_load_json(input_path))
    resolved_route_path = route_path or REPOSITORY_ROOT / scenario.route_artifact
    route = MaritimeRouteResult.model_validate(_load_json(resolved_route_path))
    dbct_snapshot = (
        load_dbct_snapshot(dbct_snapshot_path)
        if dbct_snapshot_path is not None
        else load_dbct_snapshot()
    )
    paradip_snapshot = (
        load_snapshot(paradip_snapshot_path)
        if paradip_snapshot_path is not None
        else load_snapshot()
    )

    origin = assess_dbct_vessel_compatibility(
        DbctVesselCompatibilityRequest(
            vessel=scenario.vessel,
            commodity=scenario.commodity,
            berth_id=scenario.origin_berth_id,
            reference_id=dbct_snapshot.reference_id,
        ),
        dbct_snapshot,
    )
    destination = assess_vessel_berth(
        VesselBerthFeasibilityRequest(
            vessel=scenario.vessel,
            commodity=scenario.commodity,
            berth_id=scenario.destination_berth_id,
            reference_id=paradip_snapshot.reference_id,
        ),
        paradip_snapshot,
    )
    aggregate = _aggregate_status(origin.overall_status, destination.overall_status)
    permits = aggregate != FeasibilityStatus.REJECTED
    gate = FeasibilityGate(
        aggregate_status=aggregate,
        permits_analytical_economics=permits,
        notes=(
            "Analytical economics may proceed through CONDITIONAL or UNKNOWN status, but "
            "the result is not operational clearance.",
            "Any REJECTED material constraint blocks voyage-economics execution.",
        ),
    )

    economics_result = None
    if permits:
        economics_request = VoyageEconomicsRequest(
            voyage_id="TF-RC01-BASE-V1",
            voyage_reference=scenario.title,
            calculation_as_of=scenario.calculation_as_of,
            vessel=scenario.vessel,
            commodity=scenario.commodity,
            parcel_tonnage_mt=scenario.parcel_tonnage_mt,
            origin=VoyageLocation(
                location_id=route.origin.reference.location_id,
                name=route.origin.reference.name,
                port_id=route.origin.reference.port_id,
                terminal_id=route.origin.reference.terminal_id,
                berth_id=scenario.origin_berth_id,
            ),
            destination=VoyageLocation(
                location_id=route.destination.reference.location_id,
                name=route.destination.reference.name,
                port_id=route.destination.reference.port_id,
                berth_id=scenario.destination_berth_id,
            ),
            route=_freight_route(route, scenario),
            laden_leg=SeaLegInput(
                distance=route.as_sea_distance(),
                speed=scenario.laden_speed,
            ),
            loading_rate=scenario.loading_rate,
            discharge_rate=scenario.discharge_rate,
            loading_wait=scenario.loading_wait,
            discharge_wait=scenario.discharge_wait,
            other_port_wait=scenario.other_port_wait,
            charter_structure=VoyageCharterStructure.TIME_CHARTER,
            currency=Currency.USD,
            fuel_consumption=scenario.fuel_consumption,
            bunker_prices=scenario.bunker_prices,
            time_charter_hire=scenario.time_charter_hire,
            cost_sections=scenario.cost_sections,
            feasibility_assessments=(
                FeasibilityAssessmentReference(
                    assessment_id=origin.reference_id,
                    location_id=route.origin.reference.location_id,
                    status=origin.overall_status,
                    notes=origin.reasons,
                    provenance=origin.source_provenance,
                ),
                FeasibilityAssessmentReference(
                    assessment_id=destination.reference_id,
                    location_id=route.destination.reference.location_id,
                    status=destination.overall_status,
                    notes=destination.reasons,
                    provenance=destination.source_provenance,
                ),
            ),
            assumptions=(route.as_economics_assumption(), *scenario.economic_assumptions),
            quoted_market_freight=None,
            provenance=scenario.provenance,
        )
        economics_result = calculate_voyage_economics(economics_request)

    synthetic_count = sum(
        record.provenance.is_synthetic for record in scenario.classified_inputs
    )
    total_count = len(scenario.classified_inputs)
    synthetic_content = SyntheticContentSummary(
        classified_record_count=total_count,
        synthetic_record_count=synthetic_count,
        synthetic_record_percentage=(
            Decimal(synthetic_count) * Decimal(100) / Decimal(total_count)
        ),
    )
    return TfRc01ReferenceCaseResult(
        status=(
            ReferenceScenarioStatus.CALCULATED_WITH_FEASIBILITY_CAVEATS
            if permits
            else ReferenceScenarioStatus.BLOCKED_BY_FEASIBILITY
        ),
        analytical_economics_completed=permits,
        route_artifact=scenario.route_artifact,
        route=route,
        vessel=scenario.vessel,
        origin_feasibility=origin,
        destination_feasibility=destination,
        feasibility_gate=gate,
        economics_result=economics_result,
        classified_inputs=scenario.classified_inputs,
        synthetic_content=synthetic_content,
        generated_at=scenario.calculation_as_of,
        provenance=scenario.provenance,
    )


def load_tf_rc01_result(path: Path = DEFAULT_RESULT_PATH) -> TfRc01ReferenceCaseResult:
    """Load the checked-in deterministic result without performing a live calculation."""
    return TfRc01ReferenceCaseResult.model_validate(_load_json(path))
