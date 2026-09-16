"""Explicit administrator-installed source manifests; no live fetching or built-in market data."""

import os
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from domain.external_planning import PlanningModel
from domain.freight_fixtures import FixtureSource
from domain.route_rate_forecasting import HistoricalPlanningContext, SignalObservation


class SourceInput(PlanningModel):
    source: FixtureSource
    rows: tuple[dict[str, Any], ...]


class TrainingInput(PlanningModel):
    schema_version: Literal["1.0"] = "1.0"
    sources: tuple[SourceInput, ...] = Field(min_length=1)
    contexts: tuple[HistoricalPlanningContext, ...]
    signals: tuple[SignalObservation, ...] = ()


def installed_inputs() -> TrainingInput | None:
    configured = os.environ.get("TIDEFORGE_ROUTE_RATE_DATASET")
    return TrainingInput.model_validate_json(Path(configured).read_bytes()) if configured else None


def installed_signals() -> tuple[SignalObservation, ...]:
    inputs = installed_inputs()
    return inputs.signals if inputs else ()
