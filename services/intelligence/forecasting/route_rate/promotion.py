"""Predeclared baseline comparison and promotion gates. Final test is a gate, never a tuner."""

from typing import cast

from domain.route_rate_forecasting import ModelEvaluation, PromotionPolicy, PromotionStatus, Purpose


def select_on_validation(
    results: tuple[ModelEvaluation, ...], policy: PromotionPolicy
) -> tuple[str | None, str | None]:
    eligible = [
        r
        for r in results
        if r.complete
        and r.unique_fixture_count >= policy.minimum_validation_observations
        and r.metrics.mae_usd_per_mt is not None
        and all(s.status == "SUPPORTED" for s in r.segments)
    ]
    baselines = [r for r in eligible if r.role == "BASELINE"]
    if not baselines:
        return None, None
    baseline = min(baselines, key=lambda r: (cast(float, r.metrics.mae_usd_per_mt), r.candidate_id))
    candidates = [r for r in eligible if r.role == "CANDIDATE"]
    winner = (
        min(candidates, key=lambda r: (cast(float, r.metrics.mae_usd_per_mt), r.candidate_id))
        if candidates
        else baseline
    )
    if winner.role == "CANDIDATE" and beats_baseline(winner, baseline, policy):
        return winner.candidate_id, baseline.candidate_id
    return baseline.candidate_id, baseline.candidate_id


def beats_baseline(
    candidate: ModelEvaluation, baseline: ModelEvaluation, policy: PromotionPolicy
) -> bool:
    cm, bm = candidate.metrics, baseline.metrics
    if any(
        v is None
        for v in (cm.mae_usd_per_mt, bm.mae_usd_per_mt, cm.rmse_usd_per_mt, bm.rmse_usd_per_mt)
    ):
        return False
    if not (
        cast(float, cm.mae_usd_per_mt)
        < cast(float, bm.mae_usd_per_mt) * (1 - policy.material_mae_improvement_fraction)
        and cast(float, cm.rmse_usd_per_mt) <= cast(float, bm.rmse_usd_per_mt)
    ):
        return False
    comparison = {s.segment_key: s for s in baseline.segments}
    for segment in candidate.segments:
        reference = comparison.get(segment.segment_key)
        if (
            segment.status != "SUPPORTED"
            or reference is None
            or reference.status != "SUPPORTED"
            or segment.metrics.mae_usd_per_mt is None
            or reference.metrics.mae_usd_per_mt is None
            or segment.metrics.rmse_usd_per_mt is None
            or reference.metrics.rmse_usd_per_mt is None
            or segment.metrics.rmse_usd_per_mt
            > reference.metrics.rmse_usd_per_mt * (1 + policy.maximum_segment_degradation_fraction)
            or segment.metrics.mae_usd_per_mt
            > reference.metrics.mae_usd_per_mt * (1 + policy.maximum_segment_degradation_fraction)
        ):
            return False
    return True


def promotion_decision(
    selected: ModelEvaluation | None,
    baseline: ModelEvaluation | None,
    policy: PromotionPolicy,
    *,
    purpose: Purpose,
    real_operational_rights: bool,
    sufficient_training: bool,
    sufficient_test_groups: bool,
    artifact_integrity: bool,
) -> tuple[PromotionStatus, bool, tuple[str, ...]]:
    reasons = []
    if (
        selected is None
        or baseline is None
        or not sufficient_training
        or not sufficient_test_groups
    ):
        return (
            PromotionStatus.INSUFFICIENT_EVIDENCE,
            False,
            ("MINIMUM_TEMPORAL_OR_SEGMENT_SUPPORT_NOT_MET",),
        )
    if (
        not selected.complete
        or not baseline.complete
        or any(s.status != "SUPPORTED" for s in selected.segments)
    ):
        return PromotionStatus.INSUFFICIENT_EVIDENCE, False, ("INCOMPLETE_OR_SPARSE_FINAL_TEST",)
    if selected.role == "CANDIDATE" and not beats_baseline(selected, baseline, policy):
        # No candidate/baseline re-selection after opening final test.
        return PromotionStatus.REJECTED, False, ("FROZEN_CANDIDATE_FAILED_FINAL_BASELINE_GATE",)
    if not artifact_integrity:
        return PromotionStatus.REJECTED, False, ("ARTIFACT_INTEGRITY_FAILED",)
    if purpose == "TEST_ONLY":
        reasons.append("SYNTHETIC_PIPELINE_VALIDATION_ONLY")
        return (
            PromotionStatus.CANDIDATE_WINNER
            if selected.role == "CANDIDATE"
            else PromotionStatus.BASELINE_WINNER,
            False,
            tuple(reasons),
        )
    if not real_operational_rights:
        return (
            PromotionStatus.RIGHTS_BLOCKED,
            False,
            ("REAL_TARGET_TRAINING_AND_OPERATIONAL_RIGHTS_REQUIRED",),
        )
    return (
        PromotionStatus.CHAMPION
        if selected.role == "CANDIDATE"
        else PromotionStatus.BASELINE_WINNER,
        True,
        (),
    )
