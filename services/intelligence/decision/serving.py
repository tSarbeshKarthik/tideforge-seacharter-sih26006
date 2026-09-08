"""Forecast selection before the unchanged charter evaluation algorithms."""

from __future__ import annotations

from decision.engine import evaluate_charter_decision, evaluate_shock
from domain.decision_intelligence import (
    CharterDecisionRequest,
    CharterDecisionResult,
    CharterShockRequest,
    CharterShockResult,
)
from domain.internal_ml import InternalMarketRegimeSignal, ServingSelection
from forecasting.internal_serving import (
    baseline_selection,
    internal_ml_enabled,
    select_forecast_signal,
    select_v8_fallback,
    v8_fallback,
)


def prepare_serving_request(
    request: CharterDecisionRequest,
) -> tuple[CharterDecisionRequest, ServingSelection | None]:
    if isinstance(request.market_regime_signal, InternalMarketRegimeSignal):
        raise ValueError("Internal ML signals must be constructed by server-side orchestration.")
    if not internal_ml_enabled():
        return request, None
    selection = select_forecast_signal(request.as_of)
    if selection.signal is None:
        return request, selection
    mapping = request.market_regime_mapping
    mapped = selection.signal.bounded_index_change_fraction * mapping.sensitivity
    cap = mapping.maximum_absolute_adjustment_fraction
    adjustment = max(-cap, min(cap, mapped))
    if request.scenario.freight_rate_change_fraction.low + adjustment <= -1:
        reason = "INTERNAL_REGIME_INCOMPATIBLE_WITH_SCENARIO"
        if selection.metadata.requested_model != "v8":
            return request, baseline_selection(reason)
        # Preserve the governed admissibility test for both optional models.
        selection = select_v8_fallback(request.as_of, reason)
        if selection.signal is None:
            return request, selection
        mapped = selection.signal.bounded_index_change_fraction * mapping.sensitivity
        adjustment = max(-cap, min(cap, mapped))
        if request.scenario.freight_rate_change_fraction.low + adjustment <= -1:
            return request, v8_fallback(baseline_selection(reason), reason)
    prepared = CharterDecisionRequest.model_validate(
        {**request.model_dump(), "market_regime_signal": selection.signal}
    )
    return prepared, selection


def attach_serving_metadata(
    result: CharterDecisionResult,
    selection: ServingSelection | None,
) -> CharterDecisionResult:
    if selection is None:
        return result
    ledger = result.decision_ledger_entry
    if ledger is not None:
        ledger = ledger.model_copy(
            update={
                "notes": f"{ledger.notes} Forecast selection: {selection.model_dump_json()}",
            }
        )
    return result.model_copy(
        update={
            "forecast_serving": selection.metadata,
            "warnings": (*result.warnings, *selection.metadata.warnings),
            "decision_ledger_entry": ledger,
        }
    )


def evaluate_serving_decision(request: CharterDecisionRequest) -> CharterDecisionResult:
    prepared, selection = prepare_serving_request(request)
    return attach_serving_metadata(evaluate_charter_decision(prepared), selection)


def evaluate_serving_shock(request: CharterShockRequest) -> CharterShockResult:
    prepared, selection = prepare_serving_request(request.base_request)
    result = evaluate_shock(request.model_copy(update={"base_request": prepared}))
    return result.model_copy(
        update={
            "base_result": attach_serving_metadata(result.base_result, selection),
            "shocked_result": attach_serving_metadata(result.shocked_result, selection),
        }
    )
