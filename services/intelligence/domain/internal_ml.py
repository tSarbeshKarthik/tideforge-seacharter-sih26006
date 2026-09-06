"""Non-production H10 forecast and serving provenance; no invented quantiles."""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class InternalContract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class ForecastServingMetadata(InternalContract):
    serving_mode: Literal["OFFICIAL_DEFAULT", "INTERNAL_ENABLED"]
    model_id: str
    model_status: Literal["BASELINE_WINNER", "INTERNAL_ML_WINNER"]
    serving_status: Literal[
        "BASELINE_WINNER", "INTERNAL_ML_WINNER", "ML_INTERNAL_FALLBACK_TO_BASELINE"
    ]
    horizon: int = Field(gt=0)
    target_semantics: str
    artifact_fingerprint: str | None = None
    feature_fingerprint: str | None = None
    internal_only: bool
    rights_status: str
    fallback_status: Literal["NONE", "ML_INTERNAL_FALLBACK_TO_BASELINE"] = "NONE"
    fallback_reason: str | None = None
    official_status: Literal["BASELINE_WINNER"] = "BASELINE_WINNER"
    warnings: tuple[str, ...] = ()


def bounded_h10_change(log_return: float) -> float:
    """expm1 maps log return to a dimensionless change; saturate at [-1,1].

    The +/-100% adapter bound is a numerical safety bound, not a fitted threshold.
    The existing decision policy applies its own sensitivity and usually tighter cap.
    """
    if not math.isfinite(log_return):
        raise ValueError("Non-finite internal forecast.")
    return 1.0 if log_return >= math.log(2) else max(-1.0, math.expm1(log_return))


class InternalMarketRegimeSignal(InternalContract):
    signal_type: Literal["FREIGHT_MARKET_REGIME_SIGNAL"] = "FREIGHT_MARKET_REGIME_SIGNAL"
    model_id: Literal["PANAMAX_PI_H10_V6_4_FROZEN"] = "PANAMAX_PI_H10_V6_4_FROZEN"
    as_of: datetime
    training_cutoff: date = date(2019, 7, 31)
    horizon_published_sessions: Literal[10] = 10
    target_semantics: Literal["PI_LOG_RETURN"] = "PI_LOG_RETURN"
    unit: Literal["DIMENSIONLESS_LOG_RETURN"] = "DIMENSIONLESS_LOG_RETURN"
    predicted_log_return: float
    bounded_index_change_fraction: float = Field(ge=-1, le=1)
    adapter_version: Literal["H10_EXPM1_CLAMP_V1"] = "H10_EXPM1_CLAMP_V1"
    distribution_status: Literal["UNCALIBRATED_POINT_SIGNAL_NO_QUANTILES"] = (
        "UNCALIBRATED_POINT_SIGNAL_NO_QUANTILES"
    )
    input_evidence: Literal["ARCHIVED_MENDELEY_WINDOW_NOT_CURRENT_MARKET"] = (
        "ARCHIVED_MENDELEY_WINDOW_NOT_CURRENT_MARKET"
    )
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    dataset_doi: Literal["10.17632/t76ckh2ygg.1"] = "10.17632/t76ckh2ygg.1"
    route_rate_conversion_permitted: Literal[False] = False
    serving: ForecastServingMetadata

    @model_validator(mode="after")
    def check_signal(self) -> InternalMarketRegimeSignal:
        if self.as_of.utcoffset() is None or self.as_of.date() < self.training_cutoff:
            raise ValueError("Internal signal must follow training and have a timezone.")
        if self.bounded_index_change_fraction != bounded_h10_change(self.predicted_log_return):
            raise ValueError("Internal regime mapping does not match the frozen point signal.")
        if not self.serving.internal_only or self.serving.model_status != "INTERNAL_ML_WINNER":
            raise ValueError("Internal signal requires internal-only provenance.")
        return self


class InternalServingRegistryEntry(InternalContract):
    candidate_id: Literal["PANAMAX_PI_H10_V6_4_FROZEN"]
    official_serving: Literal[False]
    internal_serving: Literal[True]
    internal_status: Literal["INTERNAL_ML_WINNER"]
    external_validation_status: Literal["USAGE_RIGHTS_UNRESOLVED"]
    frozen_manifest_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    artifact_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    archived_window_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class ServingSelection(InternalContract):
    metadata: ForecastServingMetadata
    signal: InternalMarketRegimeSignal | None = None
