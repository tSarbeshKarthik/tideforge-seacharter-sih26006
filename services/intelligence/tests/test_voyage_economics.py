"""Deterministic Phase D1 voyage-economics unit tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from domain.entities import Vessel
from domain.enums import CommodityType, Currency, FeasibilityStatus, VesselSizeClass
from domain.freight_forecasting import (
    FreightLocationReference,
    FreightMarketObservation,
    FreightMeasureType,
    FreightRoute,
    FreightUnit,
    LocationType,
    RouteDefinitionType,
)
from domain.maritime_routes import RouteDistanceRequest
from domain.provenance import SYNTHETIC_PROVENANCE
from domain.voyage_economics import (
    AssumptionClass,
    BunkerPrice,
    CostCategory,
    CostCoverageStatus,
    CostDirection,
    CostSectionInput,
    CostSectionType,
    DeliveredTonnageBasis,
    DistanceBasis,
    EconomicsAssumption,
    EconomicsCompletenessStatus,
    ExplicitCostInput,
    ExplicitDuration,
    FeasibilityAssessmentReference,
    FuelConsumptionProfile,
    FuelConsumptionRate,
    FuelOperatingMode,
    FuelType,
    HandlingRate,
    HireDaysMethod,
    SeaDistance,
    SeaLegInput,
    TimeCharterHireInput,
    VesselSpeed,
    VoyageCharterStructure,
    VoyageEconomicsRequest,
    VoyageLocation,
)
from routes.scgraph import ScgraphMaritimeDistanceProvider
from voyage import calculate_voyage_economics

NOW = datetime(2026, 9, 4, 12, tzinfo=UTC)
ROUTE_ID = "TF-ROUTE-QLD-PARADIP-COKING-COAL"


def updated[T: BaseModel](model: T, **changes: Any) -> T:
    payload = model.model_dump()
    payload.update(changes)
    return model.__class__.model_validate(payload)


def route() -> FreightRoute:
    return FreightRoute(
        route_id=ROUTE_ID,
        name="Synthetic Queensland to Paradip test route",
        definition_type=RouteDefinitionType.INTERNAL_REFERENCE,
        origin=FreightLocationReference(
            location_id="REGION-QUEENSLAND",
            name="Queensland",
            location_type=LocationType.REGION,
            country_iso2="AU",
        ),
        destination=FreightLocationReference(
            location_id="PORT-PARADIP",
            name="Paradip",
            location_type=LocationType.PORT,
            country_iso2="IN",
        ),
        commodities=(CommodityType.COKING_COAL,),
        vessel_classes=(VesselSizeClass.CAPESIZE,),
        notes="SYNTHETIC test identity; not a benchmark or asserted sailing route.",
    )


def assumption(reference: str) -> EconomicsAssumption:
    return EconomicsAssumption(
        assumption_id=reference,
        label=f"Synthetic test input {reference}",
        classification=AssumptionClass.SYNTHETIC,
        value_description="Deterministic synthetic unit-test value.",
        provenance=SYNTHETIC_PROVENANCE,
    )


def distance(
    value: str,
    reference: str,
    basis: DistanceBasis = DistanceBasis.MARITIME_ROUTE,
) -> SeaDistance:
    return SeaDistance(
        nautical_miles=Decimal(value),
        basis=basis,
        input_reference=reference,
        provenance=SYNTHETIC_PROVENANCE,
    )


def speed(value: str, reference: str) -> VesselSpeed:
    return VesselSpeed(
        knots=Decimal(value),
        input_reference=reference,
        provenance=SYNTHETIC_PROVENANCE,
    )


def fuel_rate(mode: FuelOperatingMode, fuel: FuelType, value: str) -> FuelConsumptionRate:
    return FuelConsumptionRate(
        operating_mode=mode,
        fuel_type=fuel,
        metric_tonnes_per_day=Decimal(value),
        input_reference=f"FUEL-{mode.value}-{fuel.value}",
        provenance=SYNTHETIC_PROVENANCE,
    )


def bunker_price(fuel: FuelType, value: str) -> BunkerPrice:
    return BunkerPrice(
        fuel_type=fuel,
        amount_per_metric_tonne=Decimal(value),
        currency=Currency.USD,
        as_of=NOW,
        input_reference=f"PRICE-{fuel.value}",
        provenance=SYNTHETIC_PROVENANCE,
    )


def cost_section(
    section_type: CostSectionType,
    amount: str | None = None,
    *,
    coverage: CostCoverageStatus = CostCoverageStatus.COMPLETE,
    category: CostCategory = CostCategory.OTHER_EXPLICIT_COST,
    direction: CostDirection = CostDirection.CHARGE,
) -> CostSectionInput:
    reference = f"SECTION-{section_type.value}"
    lines = ()
    if amount is not None:
        lines = (
            ExplicitCostInput(
                cost_id=f"COST-{section_type.value}",
                category=category,
                description=f"Synthetic {section_type.value} test cost",
                amount=Decimal(amount),
                currency=Currency.USD,
                direction=direction,
                calculation_method="Explicit supplied synthetic test amount",
                input_references=(reference,),
                provenance=SYNTHETIC_PROVENANCE,
            ),
        )
    return CostSectionInput(
        section_type=section_type,
        coverage_status=coverage,
        lines=lines,
        explicit_zero_confirmed=amount is None and coverage == CostCoverageStatus.COMPLETE,
        input_reference=reference,
        provenance=SYNTHETIC_PROVENANCE,
    )


def complete_request(**updates: Any) -> VoyageEconomicsRequest:
    fuel_rates = tuple(
        fuel_rate(mode, fuel, value)
        for mode, pairs in (
            (FuelOperatingMode.BALLAST_SAILING, ((FuelType.VLSFO, "20"), (FuelType.MGO_MDO, "1"))),
            (FuelOperatingMode.LADEN_SAILING, ((FuelType.VLSFO, "30"), (FuelType.MGO_MDO, "1"))),
            (FuelOperatingMode.PORT_IDLE, ((FuelType.VLSFO, "2"), (FuelType.MGO_MDO, "0.5"))),
            (FuelOperatingMode.PORT_WORKING, ((FuelType.VLSFO, "3"), (FuelType.MGO_MDO, "0.75"))),
        )
        for fuel, value in pairs
    )
    sections = (
        cost_section(
            CostSectionType.ORIGIN_PORT,
            "10000",
            category=CostCategory.PORT_DUES,
        ),
        cost_section(
            CostSectionType.DESTINATION_PORT,
            "15000",
            category=CostCategory.BERTH_CHARGES,
        ),
        cost_section(CostSectionType.TRANSIT),
        cost_section(
            CostSectionType.COMMERCIAL_ADJUSTMENTS,
            "5000",
            category=CostCategory.DEMURRAGE,
        ),
        cost_section(CostSectionType.OTHER),
    )
    refs = {
        "LADEN-DISTANCE",
        "LADEN-SPEED",
        "BALLAST-DISTANCE",
        "BALLAST-SPEED",
        "LOADING-RATE",
        "DISCHARGE-RATE",
        "LOADING-WAIT",
        "DISCHARGE-WAIT",
        "OTHER-WAIT",
        "HIRE-RATE",
        *(item.input_reference for item in fuel_rates),
        "PRICE-VLSFO",
        "PRICE-MGO_MDO",
        *(item.input_reference for item in sections),
    }
    payload: dict[str, Any] = {
        "voyage_id": "TF-D1-SYNTHETIC-VOYAGE",
        "voyage_reference": "SYNTHETIC D1 calculation test",
        "calculation_as_of": NOW,
        "vessel": Vessel(
            name="SYNTHETIC TEST VESSEL",
            size_class=VesselSizeClass.CAPESIZE,
            provenance=SYNTHETIC_PROVENANCE,
        ),
        "commodity": CommodityType.COKING_COAL,
        "parcel_tonnage_mt": Decimal("120000"),
        "origin": VoyageLocation(
            location_id="REGION-QUEENSLAND",
            name="Queensland",
            port_id="PORT-HAY-POINT",
            terminal_id="DBCT",
        ),
        "destination": VoyageLocation(
            location_id="PORT-PARADIP",
            name="Paradip",
            port_id="PORT-PARADIP",
        ),
        "ballast_origin": VoyageLocation(
            location_id="PORT-BALLAST-SYNTHETIC",
            name="Synthetic ballast origin",
        ),
        "route": route(),
        "laden_leg": SeaLegInput(
            distance=distance("2400", "LADEN-DISTANCE"),
            speed=speed("10", "LADEN-SPEED"),
        ),
        "ballast_leg": SeaLegInput(
            distance=distance("1200", "BALLAST-DISTANCE"),
            speed=speed("10", "BALLAST-SPEED"),
        ),
        "loading_rate": HandlingRate(
            metric_tonnes_per_hour=Decimal("5000"),
            input_reference="LOADING-RATE",
            provenance=SYNTHETIC_PROVENANCE,
        ),
        "discharge_rate": HandlingRate(
            metric_tonnes_per_hour=Decimal("2500"),
            input_reference="DISCHARGE-RATE",
            provenance=SYNTHETIC_PROVENANCE,
        ),
        "loading_wait": ExplicitDuration(
            hours=Decimal("24"),
            input_reference="LOADING-WAIT",
            provenance=SYNTHETIC_PROVENANCE,
        ),
        "discharge_wait": ExplicitDuration(
            hours=Decimal("12"),
            input_reference="DISCHARGE-WAIT",
            provenance=SYNTHETIC_PROVENANCE,
        ),
        "other_port_wait": ExplicitDuration(
            hours=Decimal("12"),
            input_reference="OTHER-WAIT",
            provenance=SYNTHETIC_PROVENANCE,
        ),
        "charter_structure": VoyageCharterStructure.TIME_CHARTER,
        "currency": Currency.USD,
        "fuel_consumption": FuelConsumptionProfile(
            rates=fuel_rates,
            is_complete_for_vessel=True,
        ),
        "bunker_prices": (
            bunker_price(FuelType.VLSFO, "500"),
            bunker_price(FuelType.MGO_MDO, "800"),
        ),
        "time_charter_hire": TimeCharterHireInput(
            amount_per_day=Decimal("10000"),
            currency=Currency.USD,
            days_method=HireDaysMethod.DERIVED_TOTAL_VOYAGE,
            ballast_positioning_included=True,
            input_reference="HIRE-RATE",
            provenance=SYNTHETIC_PROVENANCE,
        ),
        "cost_sections": sections,
        "feasibility_assessments": (
            FeasibilityAssessmentReference(
                assessment_id="DBCT-SYNTHETIC-CHECK",
                location_id="DBCT",
                status=FeasibilityStatus.FEASIBLE,
                provenance=SYNTHETIC_PROVENANCE,
            ),
            FeasibilityAssessmentReference(
                assessment_id="PARADIP-SYNTHETIC-CHECK",
                location_id="PORT-PARADIP",
                status=FeasibilityStatus.FEASIBLE,
                provenance=SYNTHETIC_PROVENANCE,
            ),
        ),
        "assumptions": tuple(assumption(item) for item in sorted(refs)),
        "provenance": SYNTHETIC_PROVENANCE,
    }
    payload.update(updates)
    return VoyageEconomicsRequest(**payload)


@pytest.mark.parametrize("value", ["0", "-1"])
def test_zero_or_negative_speed_is_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        speed(value, "LADEN-SPEED")


@pytest.mark.parametrize("value", ["0", "-1"])
def test_zero_or_negative_distance_is_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        distance(value, "LADEN-DISTANCE")


@pytest.mark.parametrize("value", ["0", "-1"])
def test_zero_or_negative_parcel_is_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        complete_request(parcel_tonnage_mt=Decimal(value))


def test_nautical_miles_and_knots_produce_exact_separate_sea_times() -> None:
    result = calculate_voyage_economics(complete_request())
    assert result.timeline.ballast_sea_days == Decimal("5")
    assert result.timeline.laden_sea_days == Decimal("10")


def test_loading_discharge_waiting_and_total_timeline_are_transparent() -> None:
    timeline = calculate_voyage_economics(complete_request()).timeline
    assert timeline.loading_days == Decimal("1")
    assert timeline.discharge_days == Decimal("2")
    assert timeline.loading_wait_days == Decimal("1")
    assert timeline.discharge_wait_days == Decimal("0.5")
    assert timeline.other_port_wait_days == Decimal("0.5")
    assert timeline.total_voyage_days == Decimal("20.0")
    assert timeline.calculation_lineage[-1].component == "TOTAL_VOYAGE"
    assert "LADEN-DISTANCE" in timeline.calculation_lineage[-1].input_references


def test_fuel_is_calculated_by_activity_and_multiple_fuel_types() -> None:
    result = calculate_voyage_economics(complete_request())
    assert {item.fuel_type for item in result.fuel_breakdown} == {
        FuelType.VLSFO,
        FuelType.MGO_MDO,
    }
    laden_vlsfo = next(
        item
        for item in result.fuel_breakdown
        if item.activity.value == "LADEN_SEA" and item.fuel_type == FuelType.VLSFO
    )
    assert laden_vlsfo.quantity_metric_tonnes == Decimal("300")
    assert laden_vlsfo.cost_amount == Decimal("150000")


def test_bunker_price_unit_is_strongly_validated() -> None:
    payload = bunker_price(FuelType.VLSFO, "500").model_dump()
    payload["unit"] = "USD_PER_DAY"
    with pytest.raises(ValidationError):
        BunkerPrice.model_validate(payload)


def test_missing_bunker_price_produces_partial_not_fake_zero() -> None:
    request = complete_request(bunker_prices=(bunker_price(FuelType.VLSFO, "500"),))
    result = calculate_voyage_economics(request)
    assert result.completeness_status == EconomicsCompletenessStatus.PARTIAL
    assert result.total_voyage_cost is None
    assert "bunker_price:MGO_MDO" in result.missing_inputs


def test_time_charter_hire_uses_explicit_applicable_days_method() -> None:
    request = complete_request()
    result = calculate_voyage_economics(request)
    hire = next(item for item in result.cost_lines if item.category == CostCategory.HIRE)
    assert hire.amount == Decimal("200000.0")
    assert "DERIVED_TOTAL_VOYAGE" in hire.calculation_method


def test_ambiguous_hire_day_semantics_are_rejected() -> None:
    with pytest.raises(ValidationError, match="requires applicable days"):
        TimeCharterHireInput(
            amount_per_day=Decimal("10000"),
            currency=Currency.USD,
            days_method=HireDaysMethod.EXPLICIT_CONTRACT_PERIOD,
            ballast_positioning_included=False,
            input_reference="HIRE-RATE",
            provenance=SYNTHETIC_PROVENANCE,
        )


def test_missing_port_cost_section_never_becomes_zero_or_total() -> None:
    request = complete_request(
        cost_sections=tuple(
            item
            for item in complete_request().cost_sections
            if item.section_type != CostSectionType.DESTINATION_PORT
        )
    )
    result = calculate_voyage_economics(request)
    assert result.completeness_status == EconomicsCompletenessStatus.PARTIAL
    assert result.total_voyage_cost is None
    assert "cost_section:DESTINATION_PORT" in result.missing_inputs


def test_complete_result_total_and_cost_per_tonne_are_exact() -> None:
    result = calculate_voyage_economics(complete_request())
    assert result.completeness_status == EconomicsCompletenessStatus.COMPLETE
    assert result.known_cost_subtotal == Decimal("451100.000")
    assert result.total_voyage_cost == Decimal("451100.000")
    assert result.implied_voyage_economic_cost_per_delivered_tonne == (
        Decimal("451100.000") / Decimal("120000")
    )


def test_currency_mismatch_is_rejected_without_fx_conversion() -> None:
    price = updated(bunker_price(FuelType.VLSFO, "500"), currency=Currency.AUD)
    with pytest.raises(ValidationError, match="never performs implicit FX"):
        complete_request(
            bunker_prices=(price, bunker_price(FuelType.MGO_MDO, "800"))
        )


def test_future_bunker_price_is_rejected() -> None:
    price = updated(bunker_price(FuelType.VLSFO, "500"), as_of=NOW + timedelta(days=1))
    with pytest.raises(ValidationError, match="leak future data"):
        complete_request(
            bunker_prices=(price, bunker_price(FuelType.MGO_MDO, "800"))
        )


def test_rejected_feasibility_suppresses_total_and_executability() -> None:
    rejected = FeasibilityAssessmentReference(
        assessment_id="REJECTED-TEST",
        location_id="PORT-PARADIP",
        status=FeasibilityStatus.REJECTED,
        notes=("Synthetic hard constraint violation.",),
        provenance=SYNTHETIC_PROVENANCE,
    )
    result = calculate_voyage_economics(
        complete_request(feasibility_assessments=(rejected,))
    )
    assert result.feasibility_status == FeasibilityStatus.REJECTED
    assert result.completeness_status == EconomicsCompletenessStatus.UNRESOLVED
    assert result.total_voyage_cost is None
    assert result.executable is False


def test_conditional_feasibility_is_preserved_with_complete_analysis() -> None:
    conditional = FeasibilityAssessmentReference(
        assessment_id="CONDITIONAL-TEST",
        location_id="DBCT",
        status=FeasibilityStatus.CONDITIONAL,
        notes=("Terminal confirmation required.",),
        provenance=SYNTHETIC_PROVENANCE,
    )
    result = calculate_voyage_economics(
        complete_request(feasibility_assessments=(conditional,))
    )
    assert result.feasibility_status == FeasibilityStatus.CONDITIONAL
    assert result.completeness_status == EconomicsCompletenessStatus.COMPLETE
    assert result.executable is False
    assert "Terminal confirmation required" in result.feasibility_warnings[0]


def test_synthetic_assumptions_and_cost_lineage_remain_visible() -> None:
    result = calculate_voyage_economics(complete_request())
    assert all(item.classification == AssumptionClass.SYNTHETIC for item in result.assumptions)
    assert any("Synthetic assumption retained" in item for item in result.feasibility_warnings)
    assert all(item.input_references for item in result.cost_lines)
    assert all(item.provenance for item in result.cost_lines)
    assert result.executable is False


def test_undeclared_assumption_reference_is_rejected() -> None:
    with pytest.raises(ValidationError, match="declared assumption"):
        complete_request(assumptions=(assumption("UNRELATED-INPUT"),))


def test_distance_approximation_is_explicitly_warned() -> None:
    request = complete_request()
    approximated_leg = updated(
        request.laden_leg,
        distance=distance(
            "2400",
            "LADEN-DISTANCE",
            DistanceBasis.GEODESIC_APPROXIMATION,
        ),
    )
    result = calculate_voyage_economics(
        complete_request(laden_leg=approximated_leg)
    )
    assert any("GEODESIC_APPROXIMATION" in item for item in result.feasibility_warnings)


def test_scgraph_route_quality_survives_into_timeline_and_economics_lineage() -> None:
    graph = Path(__file__).parent / "fixtures" / "marnet_tf_rc01_subset.graphjson"
    route_result = ScgraphMaritimeDistanceProvider(
        network_path=graph,
        network_sha256=(
            "c2360219e94fa15d43dc411d6749606b14a1f185bb4c939383be1ce6b42a0601"
        ),
        network_version="marnet-3.4.1-tf-rc01-subset",
        clock=lambda: NOW,
    ).distance(
        RouteDistanceRequest(
            route_id="TF-RC01-DBCT-PARADIP",
            origin_location_id="DBCT",
            destination_location_id="PORT-PARADIP",
        )
    )
    base = complete_request()
    routed_leg = updated(base.laden_leg, distance=route_result.as_sea_distance())
    routed_request = updated(
        base,
        laden_leg=routed_leg,
        assumptions=(*base.assumptions, route_result.as_economics_assumption()),
    )
    result = calculate_voyage_economics(routed_request)
    laden_line = next(
        item for item in result.timeline.calculation_lineage if item.component == "LADEN_SEA"
    )
    assert "MARITIME_ROUTE_APPROXIMATION" in laden_line.calculation_method
    assert any(
        "laden distance uses MARITIME_ROUTE_APPROXIMATION" in item
        for item in result.feasibility_warnings
    )
    assert any(
        item.provenance == route_result.provenance for item in result.assumptions
    )


def test_ballast_origin_and_leg_must_be_explicit_together() -> None:
    with pytest.raises(ValidationError, match="both be supplied"):
        complete_request(ballast_origin=None)


def test_route_endpoints_must_match_voyage_locations() -> None:
    with pytest.raises(ValidationError, match="stable route origin"):
        complete_request(
            origin=VoyageLocation(location_id="REGION-OTHER", name="Other")
        )


def test_complete_empty_cost_section_requires_explicit_zero_confirmation() -> None:
    with pytest.raises(ValidationError, match="explicit zero confirmation"):
        CostSectionInput(
            section_type=CostSectionType.TRANSIT,
            coverage_status=CostCoverageStatus.COMPLETE,
            input_reference="SECTION-TRANSIT",
            provenance=SYNTHETIC_PROVENANCE,
        )


def test_demurrage_and_despatch_are_separate_explicit_directions() -> None:
    with pytest.raises(ValidationError, match="Despatch must be represented as a credit"):
        ExplicitCostInput(
            cost_id="DESPATCH-TEST",
            category=CostCategory.DESPATCH,
            description="Synthetic despatch",
            amount=Decimal("100"),
            currency=Currency.USD,
            direction=CostDirection.CHARGE,
            calculation_method="Explicit supplied amount",
            input_references=("SECTION-COMMERCIAL_ADJUSTMENTS",),
            provenance=SYNTHETIC_PROVENANCE,
        )


def test_missing_handling_input_makes_timeline_and_total_partial() -> None:
    result = calculate_voyage_economics(complete_request(loading_rate=None))
    assert result.timeline.loading_days is None
    assert result.timeline.total_voyage_days is None
    assert result.completeness_status == EconomicsCompletenessStatus.PARTIAL
    assert result.total_voyage_cost is None


def test_explicit_delivered_tonnage_controls_cost_per_tonne_denominator() -> None:
    result = calculate_voyage_economics(
        complete_request(
            delivered_tonnage_basis=DeliveredTonnageBasis.EXPLICIT_DELIVERED_TONNAGE,
            explicit_delivered_tonnage_mt=Decimal("119000"),
        )
    )
    assert result.delivered_tonnage_mt == Decimal("119000")
    assert result.implied_voyage_economic_cost_per_delivered_tonne == (
        result.total_voyage_cost / Decimal("119000")  # type: ignore[operator]
    )


def test_no_vessel_class_fuel_inference_occurs() -> None:
    result = calculate_voyage_economics(complete_request(fuel_consumption=None))
    assert result.fuel_breakdown == ()
    assert "fuel_consumption_profile" in result.missing_inputs
    assert result.total_voyage_cost is None


def test_coa_context_is_represented_but_not_invented() -> None:
    request = complete_request(
        charter_structure=VoyageCharterStructure.CONTRACT_OF_AFFREIGHTMENT,
        time_charter_hire=None,
    )
    result = calculate_voyage_economics(request)
    assert result.completeness_status == EconomicsCompletenessStatus.PARTIAL
    assert "coa_context" in result.missing_inputs


def test_market_freight_observation_is_preserved_but_never_used_as_cost() -> None:
    quoted = FreightMarketObservation(
        observed_at=NOW,
        observation_date=NOW.date(),
        measure_type=FreightMeasureType.FIXTURE_RATE_USD_PER_TONNE,
        value=Decimal("25"),
        unit=FreightUnit.USD_PER_METRIC_TONNE,
        currency=Currency.USD,
        route_id=ROUTE_ID,
        vessel_class=VesselSizeClass.CAPESIZE,
        provenance=SYNTHETIC_PROVENANCE,
        is_synthetic=True,
    )
    result = calculate_voyage_economics(complete_request(quoted_market_freight=quoted))
    assert result.quoted_market_freight == quoted
    assert result.market_freight_rate is None
    assert result.cost_semantic == "IMPLIED_VOYAGE_ECONOMIC_COST"
    assert all("market freight" not in item.description.casefold() for item in result.cost_lines)
