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
    model_status: Literal[
        "BASELINE_WINNER", "INTERNAL_ML_WINNER", "INTERNAL_V8_EXTENDED_HISTORY_POINT"
    ]
    serving_status: Literal[
        "BASELINE_WINNER",
        "INTERNAL_ML_WINNER",
        "ML_INTERNAL_FALLBACK_TO_BASELINE",
        "INTERNAL_V8_EXTENDED_HISTORY_POINT",
        "V8_INTERNAL_FALLBACK_TO_V64",
        "V8_INTERNAL_FALLBACK_TO_BASELINE",
    ]
    horizon: int = Field(gt=0)
    target_semantics: str
    artifact_fingerprint: str | None = None
    feature_fingerprint: str | None = None
    internal_only: bool
    rights_status: str
    fallback_status: Literal[
        "NONE",
        "ML_INTERNAL_FALLBACK_TO_BASELINE",
        "V8_INTERNAL_FALLBACK_TO_V64",
        "V8_INTERNAL_FALLBACK_TO_BASELINE",
    ] = "NONE"
    fallback_reason: str | None = None
    official_status: Literal["BASELINE_WINNER"] = "BASELINE_WINNER"
    warnings: tuple[str, ...] = ()
    # Omitted for the existing v6.4 and official contracts, preserving their JSON.
    requested_model: Literal["v8"] | None = Field(default=None, exclude_if=lambda v: v is None)
    model_generation: Literal["v8"] | None = Field(default=None, exclude_if=lambda v: v is None)
    model_family: Literal["RandomForest"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    model_scope: Literal["POINT_FORECAST_ONLY"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    training_cutoff: date | None = Field(default=None, exclude_if=lambda v: v is None)
    archived_context: Literal[True] | None = Field(default=None, exclude_if=lambda v: v is None)
    point_reproduction_status: Literal["REPRODUCED"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    probabilistic_reproduction_status: Literal["NOT_REPRODUCED"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    probabilistic_serving: Literal[False] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    benchmark_status: Literal["RETROSPECTIVE_LOCKBOX_NOT_PRISTINE"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    raw_prediction: float | None = Field(default=None, exclude_if=lambda v: v is None)
    served_prediction: float | None = Field(default=None, exclude_if=lambda v: v is None)
    prediction_clipped: bool | None = Field(default=None, exclude_if=lambda v: v is None)
    training_envelope: float | None = Field(default=None, gt=0, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def check_v8_scope(self) -> ForecastServingMetadata:
        if (
            self.model_generation == "v8"
            or self.model_status == "INTERNAL_V8_EXTENDED_HISTORY_POINT"
        ):
            if (
                self.model_id != "PANAMAX_PI_H10_V8_EXTENDED_POINT"
                or self.model_status != "INTERNAL_V8_EXTENDED_HISTORY_POINT"
                or self.serving_status != "INTERNAL_V8_EXTENDED_HISTORY_POINT"
                or self.model_generation != "v8"
                or self.model_family != "RandomForest"
                or self.model_scope != "POINT_FORECAST_ONLY"
                or self.horizon != 10
                or self.target_semantics != "PI_LOG_RETURN"
                or not self.internal_only
                or self.serving_mode != "INTERNAL_ENABLED"
                or self.archived_context is not True
                or self.point_reproduction_status != "REPRODUCED"
                or self.probabilistic_reproduction_status != "NOT_REPRODUCED"
                or self.probabilistic_serving is not False
                or self.benchmark_status != "RETROSPECTIVE_LOCKBOX_NOT_PRISTINE"
                or self.rights_status != "USAGE_RIGHTS_UNRESOLVED"
                or self.training_cutoff != date(2025, 3, 20)
                or self.raw_prediction is None
                or self.served_prediction is None
                or self.training_envelope is None
                or self.prediction_clipped is None
                or self.fallback_status != "NONE"
            ):
                raise ValueError("v8 requires complete internal archived PI point-only provenance.")
            expected = max(
                -self.training_envelope, min(self.training_envelope, self.raw_prediction)
            )
            if self.served_prediction != expected or self.prediction_clipped != (
                self.raw_prediction != expected
            ):
                raise ValueError("v8 clipping metadata must describe the actual served prediction.")
            if self.prediction_clipped and "V8_POINT_PREDICTION_CLIPPED" not in self.warnings:
                raise ValueError("v8 clipping must be explicitly warned.")
        return self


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
    model_id: Literal["PANAMAX_PI_H10_V6_4_FROZEN", "PANAMAX_PI_H10_V8_EXTENDED_POINT"] = (
        "PANAMAX_PI_H10_V6_4_FROZEN"
    )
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
    input_evidence: Literal[
        "ARCHIVED_MENDELEY_WINDOW_NOT_CURRENT_MARKET",
        "ARCHIVED_EXTENDED_HISTORY_RIGHTS_UNRESOLVED_NOT_CURRENT_MARKET",
    ] = "ARCHIVED_MENDELEY_WINDOW_NOT_CURRENT_MARKET"
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    dataset_doi: Literal["10.17632/t76ckh2ygg.1"] | None = "10.17632/t76ckh2ygg.1"
    route_rate_conversion_permitted: Literal[False] = False
    serving: ForecastServingMetadata

    @model_validator(mode="after")
    def check_signal(self) -> InternalMarketRegimeSignal:
        if self.as_of.utcoffset() is None or self.as_of.date() < self.training_cutoff:
            raise ValueError("Internal signal must follow training and have a timezone.")
        if self.bounded_index_change_fraction != bounded_h10_change(self.predicted_log_return):
            raise ValueError("Internal regime mapping does not match the frozen point signal.")
        expected_status = (
            "INTERNAL_V8_EXTENDED_HISTORY_POINT"
            if self.model_id == "PANAMAX_PI_H10_V8_EXTENDED_POINT"
            else "INTERNAL_ML_WINNER"
        )
        if not self.serving.internal_only or self.serving.model_status != expected_status:
            raise ValueError("Internal signal requires internal-only provenance.")
        if self.model_id == "PANAMAX_PI_H10_V8_EXTENDED_POINT" and (
            self.training_cutoff != date(2025, 3, 20)
            or self.as_of.date() != self.training_cutoff
            or self.dataset_doi is not None
            or self.serving.model_id != self.model_id
            or self.predicted_log_return != self.serving.served_prediction
            or self.input_evidence
            != "ARCHIVED_EXTENDED_HISTORY_RIGHTS_UNRESOLVED_NOT_CURRENT_MARKET"
        ):
            raise ValueError("v8 signal must retain its archived point-only source lineage.")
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
