"""SYNTHETIC UNIT-TEST INPUTS ONLY. No value here is real freight evidence.

The eligible-path factory simulates a source asserting ENTERPRISE/non-synthetic
classification solely to test the validator. It is never installed as a dataset,
exported as market evidence, or used by an operational/forecasting engine.
"""

from datetime import UTC, datetime
from typing import Any

from domain.cost_scope import CostComponent
from domain.external_planning import ExecutionMode
from domain.freight_fixtures import RATE_BASIS, FixtureSource
from domain.procurement import ProcurementRequest
from domain.route_rate import RouteRateReadinessRequest

AS_OF = datetime(2026, 6, 1, tzinfo=UTC)
MODE = ExecutionMode.RESEARCH_ANALYSIS
SOURCE = FixtureSource(
    source_id="SYNTHETIC-UNIT-TEST-SOURCE",
    source_version="test-v1",
    raw_sha256="a" * 64,
    evidence_locator="test://synthetic-source-assertion-not-market-evidence",
)


def basis() -> dict[str, Any]:
    return {
        "contract_type": "SPOT",
        "rate_basis_id": RATE_BASIS,
        "rate_status": "CONCLUDED_FIXTURE",
        "gross_or_net": "GROSS",
        "commission_status": "INCLUDED",
        "cost_scope": {
            "cost_scope_id": "SYNTHETIC-TEST-SCOPE",
            "perspective": "CHARTERER",
            "allocations": [
                {
                    "component": c.value,
                    "treatment": "SEPARATE",
                    "evidence_reference": "test://synthetic-scope",
                }
                for c in CostComponent
            ],
        },
    }


def fixture_row(**changes: Any) -> dict[str, Any]:
    """Synthetic representation of a source assertion, never a real fixture."""
    return {
        **basis(),
        **SOURCE.model_dump(),
        "schema_version": "1.0",
        "fixture_id": "SYNTHETIC-UNIT-TEST-FIXTURE",
        "source_record_id": "TEST-ROW-1",
        "revision_id": 0,
        "fixture_date": "2026-05-01",
        "label_available_at": "2026-05-02T00:00:00Z",
        "ingested_at": "2026-06-01T00:00:00Z",
        "timestamp_precision": "SECOND",
        "origin_location_id": "TERMINAL-DBCT",
        "destination_location_id": "PORT-PARADIP",
        "route_definition_version": "test-route-v1",
        "vessel_class": "PANAMAX",
        "commodity": "COKING_COAL",
        "cargo_quantity_mt": 75000,
        "quantity_basis": "WET_METRIC_TONNE",
        "laycan_start": "2026-05-10",
        "laycan_end": "2026-05-15",
        "target_measure": "FIXTURE_RATE",
        "target_unit": "USD_PER_MT",
        "freight_rate_usd_per_mt": 20,
        "provenance_quality": "ENTERPRISE",
        "rights_id": "SYNTHETIC-TEST-RIGHTS",
        "allowed_uses": ["TRAINING", "RESEARCH"],
        "rights_valid_from": "2026-01-01T00:00:00Z",
        "rights_valid_to": "2027-01-01T00:00:00Z",
        "redistribution_policy": "PROHIBITED",
        "is_synthetic": False,
        "quality_flags": [],
        **changes,
    }


def route_request(**changes: Any) -> RouteRateReadinessRequest:
    return RouteRateReadinessRequest.model_validate(
        {
            "schema_version": "1.0",
            "request_id": "SYNTHETIC-TEST-ROUTE-REQUEST",
            "as_of": AS_OF,
            "mode": MODE,
            "origin_location_id": "TERMINAL-DBCT",
            "destination_location_id": "PORT-PARADIP",
            "route_definition_version": "test-route-v1",
            "vessel_class": "PANAMAX",
            "commodity": "COKING_COAL",
            "cargo_quantity_mt": 75000,
            "quantity_basis": "WET_METRIC_TONNE",
            "commercial_basis": basis(),
            "fixing_horizon_start": "2026-06-01",
            "fixing_horizon_end": "2026-06-15",
            "shipment_window_start": "2026-06-15",
            "shipment_window_end": "2026-06-30",
            **changes,
        }
    )


def procurement_request(**changes: Any) -> ProcurementRequest:
    return ProcurementRequest.model_validate(
        {
            "schema_version": "1.0",
            "request_id": "SYNTHETIC-TEST-PROCUREMENT",
            "as_of": AS_OF,
            "mode": MODE,
            "commodity": "COKING_COAL",
            "total_cargo_quantity_mt": 150000,
            "quantity_basis": "WET_METRIC_TONNE",
            "origin_location_id": "TERMINAL-DBCT",
            "destination_location_id": "PORT-PARADIP",
            "route_definition_version": "test-route-v1",
            "shipment_window_start": "2026-06-15",
            "shipment_window_end": "2026-06-30",
            "contract_horizon_start": "2026-06-01",
            "contract_horizon_end": "2026-08-01",
            "permitted_vessel_classes": ["PANAMAX"],
            "preferred_vessel_classes": [],
            "risk_preference": "BALANCED",
            "commercial_basis": basis(),
            "number_of_voyages": {"minimum": 2, "maximum": 2},
            "minimum_parcel_mt": 75000,
            "maximum_parcel_mt": 75000,
            "operator_evidence": [],
            **changes,
        }
    )
