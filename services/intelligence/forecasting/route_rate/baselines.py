"""Naive benchmarks use only exact comparable historical observations available at origin."""

from statistics import median

from domain.route_rate_forecasting import CandidateSpec
from forecasting.route_rate.features import FeatureRow


def baseline_prediction(
    spec: CandidateSpec, row: FeatureRow, *, as_of_day: int, month: int
) -> float | None:
    history = row.history
    if not history:
        return None
    if spec.kind == "LAST_FIXTURE":
        last = history[-1]
        return (
            last.freight_rate_usd_per_mt
            if as_of_day - last.fixture_date.toordinal() <= spec.maximum_age_days
            else None
        )
    if spec.kind == "TRAILING_MEDIAN":
        values = [
            f.freight_rate_usd_per_mt
            for f in history
            if as_of_day - f.fixture_date.toordinal() <= spec.trailing_days
        ]
    elif spec.kind == "SEASONAL_MEDIAN":
        values = [f.freight_rate_usd_per_mt for f in history if f.fixture_date.month == month]
    else:
        raise ValueError("Not a naive baseline.")
    return float(median(values)) if len(values) >= spec.minimum_support else None


def default_candidates() -> tuple[CandidateSpec, ...]:
    return (
        CandidateSpec(candidate_id="last-comparable", kind="LAST_FIXTURE", role="BASELINE"),
        CandidateSpec(candidate_id="trailing-median", kind="TRAILING_MEDIAN", role="BASELINE"),
        CandidateSpec(candidate_id="seasonal-median", kind="SEASONAL_MEDIAN", role="BASELINE"),
        CandidateSpec(
            candidate_id="pooled-ridge-benchmark", kind="RIDGE", role="BASELINE", ridge_alpha=10
        ),
        CandidateSpec(
            candidate_id="ridge-candidate", kind="RIDGE", role="CANDIDATE", ridge_alpha=1
        ),
        CandidateSpec(candidate_id="gradient-boosting", kind="GRADIENT_BOOSTING", role="CANDIDATE"),
    )
