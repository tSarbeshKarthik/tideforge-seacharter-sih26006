"""Independent external readiness gates; no optimization and no reference-case substitution."""

from domain.enums import ProvenanceQuality
from domain.external_planning import (
    ExecutionMode,
    ReadinessCheck,
    RouteRateModelReadiness,
)
from domain.external_planning import (
    PlanningReason as R,
)
from domain.external_planning import (
    ReadinessStatus as S,
)
from domain.procurement import ProcurementReadinessResponse, ProcurementRequest
from domain.route_rate import RouteRateReadinessRequest
from forecasting.fixture_ingestion import commercial_reasons
from forecasting.location_scope import ROOT, location_for
from forecasting.route_rate_readiness import FixtureDataset, assess_route_rate_readiness


def _check(status: S, code: R, detail: str) -> ReadinessCheck:
    return ReadinessCheck(status=status, reasons=(code,), detail=detail)


def _location_evidence(location_id: str, role: str) -> ReadinessCheck:
    location = location_for(location_id)
    if location is None or role not in location.roles:
        return _check(S.UNKNOWN, R.ROUTE_IDENTITY_UNRESOLVED, "Location role is unresolved.")
    if location.reference_paths and all((ROOT / p).is_file() for p in location.reference_paths):
        return _check(
            S.PARTIAL,
            R.CLEARANCE_NOT_ASSESSED,
            "Existing reference evidence is present; this request has no operational clearance.",
        )
    return _check(
        S.UNKNOWN,
        R.EVIDENCE_REQUIRED,
        "Location naming does not establish operational evidence or acceptance rules.",
    )


def assess_procurement_readiness(
    request: ProcurementRequest,
    datasets: tuple[FixtureDataset, ...] = (),
) -> ProcurementReadinessResponse:
    # Require field-level provenance for supplied values, including optional constraints.
    metadata = {"schema_version", "request_id", "mode", "as_of", "operator_evidence"}
    required = {
        name
        for name, value in request.model_dump().items()
        if name not in metadata and value is not None
    }
    evidence = {item.field_name: item for item in request.operator_evidence}
    missing = sorted(
        name
        for name in required
        if name not in evidence
        or (
            evidence[name].available_at > request.as_of
            or evidence[name].provenance_quality == ProvenanceQuality.UNKNOWN
            or (
                request.mode == ExecutionMode.OPERATIONAL_DECISION_SUPPORT
                and (
                    evidence[name].provenance_quality == ProvenanceQuality.SYNTHETIC
                    or evidence[name].is_assumption
                )
            )
        )
    )
    validity = ReadinessCheck(
        status=S.OPERATOR_INPUT_REQUIRED if missing else S.READY,
        reasons=(R.OPERATOR_EVIDENCE_REQUIRED,) if missing else (),
        detail="Evidence required for: " + ", ".join(missing)
        if missing
        else "Request is structurally valid and supplied fields have mode-compatible evidence.",
    )
    # A multi-voyage total is not a per-fixture parcel. Do not invent vessel loads or allocations.
    parcel = (
        request.minimum_parcel_mt
        if (
            request.minimum_parcel_mt is not None
            and request.minimum_parcel_mt == request.maximum_parcel_mt
        )
        else None
    )
    if request.number_of_voyages and (
        request.number_of_voyages.minimum == request.number_of_voyages.maximum == 1
    ):
        parcel = request.total_cargo_quantity_mt
    assessments = (
        tuple(
            assess_route_rate_readiness(
                RouteRateReadinessRequest(
                    schema_version="1.0",
                    request_id=request.request_id,
                    mode=request.mode,
                    as_of=request.as_of,
                    origin_location_id=request.origin_location_id,
                    destination_location_id=request.destination_location_id,
                    route_definition_version=request.route_definition_version,
                    vessel_class=vessel,
                    commodity=request.commodity,
                    cargo_quantity_mt=parcel,
                    quantity_basis=request.quantity_basis,
                    commercial_basis=request.commercial_basis,
                    fixing_horizon_start=request.contract_horizon_start,
                    fixing_horizon_end=request.shipment_window_start,
                    shipment_window_start=request.shipment_window_start,
                    shipment_window_end=request.shipment_window_end,
                ),
                datasets,
            )
            for vessel in sorted(request.permitted_vessel_classes)
        )
        if parcel is not None
        else ()
    )
    route_data = ReadinessCheck(
        status=S.READY
        if assessments and all(a.data_readiness.status == S.READY for a in assessments)
        else S.DATA_REQUIRED
        if assessments
        else S.OPERATOR_INPUT_REQUIRED,
        reasons=tuple(sorted({r for a in assessments for r in a.data_readiness.blocked_reasons}))
        if assessments
        else (R.PARCEL_QUANTITY_REQUIRED,),
        detail="Parcel assessed across permitted classes; statistical sufficiency unassessed."
        if assessments
        else "Specify an exact parcel (equal min/max) or exactly one voyage; no load inferred.",
    )
    contract_reasons = commercial_reasons(request.commercial_basis)
    return ProcurementReadinessResponse(
        request=request,
        operator_request_validity=validity,
        route_rate_data=route_data,
        route_rate_model=RouteRateModelReadiness(),
        route_rate_assessments=assessments,
        origin_operational_evidence=_location_evidence(request.origin_location_id, "ORIGIN"),
        destination_operational_evidence=_location_evidence(
            request.destination_location_id, "DESTINATION"
        ),
        vessel_class_evidence=_check(
            S.UNKNOWN,
            R.EVIDENCE_REQUIRED,
            "A vessel class is not a vessel specification or acceptance assessment.",
        ),
        voyage_economic_inputs=_check(
            S.OPERATOR_INPUT_REQUIRED,
            R.ECONOMIC_INPUTS_REQUIRED,
            "Cost scope records inclusions; sourced amounts and voyage inputs are absent.",
        ),
        contract_inputs=ReadinessCheck(
            status=S.PARTIAL if not contract_reasons else S.OPERATOR_INPUT_REQUIRED,
            reasons=tuple(sorted({R.CONTRACT_INPUTS_REQUIRED, *contract_reasons})),
            detail="Basis recorded; executable SPOT/COA terms and schedules still required.",
        ),
        optimization_readiness=_check(
            S.BLOCKED,
            R.PLANNING_EVALUATION_REQUIRED,
            "Evaluate /v1/planning/procurement-plan with vessel, cost, schedule "
            "and scenario evidence.",
        ),
        execution_readiness=_check(
            S.BLOCKED,
            R.EXECUTION_BLOCKED,
            "Readiness screening is not a procurement plan or operational clearance.",
        ),
    )
