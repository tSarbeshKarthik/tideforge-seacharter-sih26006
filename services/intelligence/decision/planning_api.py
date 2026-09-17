"""Typed planning endpoints with explicitly installed server-side evidence/services."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query

from decision.ledger import DecisionLedger, LedgerUnavailableError, ledger_path
from decision.planning import plan_procurement
from decision.planning_forecasts import ForecastService, installed_forecast_service
from domain.planning_inputs import ProcurementPlanRequest
from domain.planning_results import ContractComparison, ProcurementPlanResult, VesselCandidateResult
from optimization.candidate_builder import build_candidates
from optimization.planning_evidence import PlanningCatalog, installed_planning_catalog

router = APIRouter(prefix="/v1/planning", tags=["External procurement planning v2"])


def api_planning_catalog() -> PlanningCatalog:
    try:
        return installed_planning_catalog()
    except (ValueError, OSError) as exc:
        raise HTTPException(
            status_code=503, detail={"reason": "INVALID_PLANNING_EVIDENCE"}
        ) from exc


def api_forecast_service() -> ForecastService:
    try:
        return installed_forecast_service()
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=503, detail={"reason": "INVALID_FORECAST_SOURCE"}) from exc


Catalog = Annotated[PlanningCatalog, Depends(api_planning_catalog)]
Service = Annotated[ForecastService, Depends(api_forecast_service)]


@router.post("/procurement-plan", response_model=ProcurementPlanResult)
def procurement_plan(
    request: ProcurementPlanRequest, catalog: Catalog, service: Service
) -> ProcurementPlanResult:
    return plan_procurement(request, catalog, service)


@router.post("/vessel-candidates", response_model=VesselCandidateResult)
def vessel_candidates(request: ProcurementPlanRequest, catalog: Catalog) -> VesselCandidateResult:
    try:
        candidates = build_candidates(request, catalog)
    except (ValueError, OSError, RuntimeError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail={"reason": "CANDIDATE_INPUT_OR_LIMIT"}) from exc
    return VesselCandidateResult(
        candidates=candidates,
        blocked_reasons=tuple(sorted({x for c in candidates for x in c.blocked_reasons})),
    )


@router.post("/contract-comparison", response_model=ContractComparison)
def contract_comparison(
    request: ProcurementPlanRequest, catalog: Catalog, service: Service
) -> ContractComparison:
    return ContractComparison(plan=plan_procurement(request, catalog, service))


@router.post("/scenario-analysis", response_model=ProcurementPlanResult)
def scenario_analysis(
    request: ProcurementPlanRequest, catalog: Catalog, service: Service
) -> ProcurementPlanResult:
    return plan_procurement(request, catalog, service)


@router.post("/commit")
def commit_plan(
    request: ProcurementPlanRequest, catalog: Catalog, service: Service
) -> dict[str, Any]:
    result = plan_procurement(request, catalog, service)
    try:
        receipt = DecisionLedger(ledger_path()).append(result, catalog_version=catalog.version)
    except LedgerUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "reason": "LEDGER_UNAVAILABLE",
                "durable": False,
                "message": "Decision was not committed. Retry or run an uncommitted evaluation.",
            },
        ) from exc
    return {"plan": result.model_dump(mode="json"), "record": receipt}


@router.get("/records")
def recent_records(limit: Annotated[int, Query(ge=1, le=50)] = 10) -> list[dict[str, Any]]:
    try:
        return DecisionLedger(ledger_path()).read(limit=limit)
    except LedgerUnavailableError as exc:
        raise HTTPException(status_code=503, detail={"reason": "LEDGER_UNAVAILABLE"}) from exc


@router.get("/records/{identifier}")
def decision_record(identifier: str) -> dict[str, Any]:
    if len(identifier) > 128:
        raise HTTPException(status_code=422, detail={"reason": "INVALID_IDENTIFIER"})
    try:
        rows = DecisionLedger(ledger_path()).read(identifier, limit=1)
    except LedgerUnavailableError as exc:
        raise HTTPException(status_code=503, detail={"reason": "LEDGER_UNAVAILABLE"}) from exc
    if not rows:
        raise HTTPException(status_code=404, detail={"reason": "RECORD_NOT_FOUND"})
    return rows[0]
