"""Prompt-2 runtime adapter. Synthetic reference rates never enter operational serving."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from domain.planning_inputs import ProcurementPlanRequest
from domain.planning_results import VoyagePlan
from domain.route_rate_forecasting import RouteRateForecastRequest, RouteRateForecastResult
from forecasting.route_rate.registry import installed_registry
from forecasting.route_rate.runtime import forecast_route_rate
from forecasting.route_rate.source_io import installed_signals
from forecasting.route_rate_readiness import installed_fixture_catalog

ForecastService = Callable[[RouteRateForecastRequest], RouteRateForecastResult]


def installed_forecast_service() -> ForecastService:
    models = installed_registry()
    catalog = installed_fixture_catalog()
    signals = installed_signals()
    return lambda request: forecast_route_rate(request, models, catalog, signals)


@dataclass
class ForecastLookup:
    request: ProcurementPlanRequest
    service: ForecastService
    cache: dict[str, tuple[float | None, RouteRateForecastResult | None, str | None]] = field(
        default_factory=dict
    )

    def rate(
        self, voyage: VoyagePlan, fixing: date
    ) -> tuple[float | None, RouteRateForecastResult | None, str | None]:
        p = self.request.procurement
        req = RouteRateForecastRequest(
            schema_version="1.0",
            request_id=p.request_id,
            mode=p.mode,
            as_of=p.as_of,
            origin_location_id=voyage.route.origin_location_id,
            destination_location_id=voyage.route.destination_location_id,
            route_definition_version=voyage.route.route_definition_version,
            vessel_class=voyage.vessel_class,
            commodity=p.commodity,
            cargo_quantity_mt=voyage.cargo_mt,
            quantity_basis=p.quantity_basis,
            commercial_basis=p.commercial_basis,
            fixing_horizon_start=fixing,
            fixing_horizon_end=fixing,
            shipment_window_start=voyage.loading_date,
            shipment_window_end=voyage.loading_date,
        )
        key = req.model_dump_json()
        if key in self.cache:
            return self.cache[key]
        references = [
            x
            for x in self.request.reference_rates
            if x.vessel_class == voyage.vessel_class
            and x.origin_location_id == voyage.route.origin_location_id
            and x.destination_location_id == voyage.route.destination_location_id
            and x.fixing_date == fixing
            and x.commercial_basis.comparison_key() == p.commercial_basis.comparison_key()
        ]
        if references and p.mode != "OPERATIONAL_DECISION_SUPPORT":
            if (
                len(references) == 1
                and references[0].evidence.usable(p)
                and references[0].evidence.quality == "SYNTHETIC"
            ):
                out = (references[0].usd_per_mt, None, None)
                self.cache[key] = out
                return out
        forecast = self.service(req)
        valid = (
            forecast.status == "FORECAST"
            and forecast.rights_status == "CLEARED"
            and forecast.request == req
            and forecast.evidence is not None
            and forecast.evidence.claims_boundary == "GOVERNED_FIXTURE_EVALUATION"
        )
        result = (
            forecast.point_estimate_usd_per_mt if valid else None,
            forecast,
            None if valid else "RATE_" + forecast.status,
        )
        self.cache[key] = result
        return result
