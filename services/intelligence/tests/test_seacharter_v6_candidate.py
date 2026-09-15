"""Governance and reproducibility tests for the experimental H10 candidate."""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from forecasting.runtime import load_model_registry
from forecasting.seacharter_candidate import (
    EMBARGO_SESSIONS,
    EXPECTED_BDI_SHA256,
    EXPECTED_CMO_SHA256,
    HORIZON_SESSIONS,
    BdiDataset,
    CandidateAuditError,
    _inner_weights,
    audit_v62_cti_bug,
    audit_zip_package,
    build_pi_h10_features,
    read_zip_member,
)

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = ROOT / "data" / "reference" / "freight"
AUDIT_PATH = REFERENCE / "evaluations" / "panamax_pi_h10_v6_3_retrospective.json"
AUDIT = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
VALIDATION = json.loads(
    (REFERENCE / "mendeley_t76ckh2ygg_v1_validation.json").read_text(encoding="utf-8")
)
SUPPORTING = json.loads(
    (REFERENCE / "supporting_source_registry.json").read_text(encoding="utf-8")
)


def _synthetic_bdi(count: int = 100) -> BdiDataset:
    """Create clearly synthetic positive index histories for contract tests."""
    positions = np.arange(count, dtype=np.float64)
    values = {
        "HSI": 500 + positions,
        "SI": 900 + positions * 1.2,
        "PI": 1000 + positions * 1.5,
        "CI": 1500 + positions * 1.7,
        "DTI": 600 + positions * 0.4,
        "CTI": np.full(count, np.nan, dtype=np.float64),
    }
    return BdiDataset(
        dates=tuple(date(2020, 1, 1) + timedelta(days=index) for index in range(count)),
        values=values,
        source_sha256="0" * 64,
    )


def test_zip_package_inspection_hashes_members_without_loading_joblib(tmp_path: Path) -> None:
    package = tmp_path / "candidate.adding"
    with ZipFile(package, "w") as archive:
        archive.writestr("safe/source.py", b"print('synthetic fixture')")
        archive.writestr("safe/untrusted.joblib", b"not a real pickle")
    audit = audit_zip_package(package)
    assert audit.container_sha256 == hashlib.sha256(package.read_bytes()).hexdigest()
    assert len(audit.members) == 2
    serialized = next(item for item in audit.members if item.path.endswith(".joblib"))
    assert serialized.untrusted_serialized_artifact is True
    with pytest.raises(CandidateAuditError, match="may not be loaded"):
        read_zip_member(package, serialized.path)


def test_bdi_checksum_identity_matches_validated_mendeley_copy() -> None:
    assert AUDIT["dataset"]["bdi_sha256"] == EXPECTED_BDI_SHA256
    assert VALIDATION["received_file"]["sha256"] == EXPECTED_BDI_SHA256
    assert AUDIT["dataset"]["doi"] == "10.17632/t76ckh2ygg.1"
    assert AUDIT["dataset"]["licence"] == "CC-BY-4.0"


def test_cmo_checksum_identity_matches_approved_supporting_source() -> None:
    pink_sheet = next(
        item for item in SUPPORTING["entries"] if item["source_id"].startswith("WORLD-BANK")
    )
    assert AUDIT["dataset"]["cmo_sha256"] == EXPECTED_CMO_SHA256
    assert pink_sheet["metadata"]["content_sha256"] == EXPECTED_CMO_SHA256
    assert pink_sheet["use_status"] == "APPROVED_SUPPORTING_FEATURE"


def test_original_v62_pi_metrics_are_independently_reproduced() -> None:
    reproduction = AUDIT["v6_2_reproduction"]
    assert reproduction["label"] == "V6_2_RETROSPECTIVE_REPRODUCTION"
    assert reproduction["materially_different_from_supplied_metrics"] is False
    assert reproduction["comparison"]["mae"]["recomputed"] == pytest.approx(
        0.1403385974, abs=0.002
    )
    assert reproduction["comparison"]["rmse"]["recomputed"] == pytest.approx(
        0.1957892300, abs=0.002
    )
    assert reproduction["comparison"]["directional_accuracy"]["recomputed"] == pytest.approx(
        0.5842696629
    )
    assert reproduction["comparison"]["zero_return_mae"]["recomputed"] == pytest.approx(
        0.1523554710
    )


def test_accidental_cti_inclusion_is_detected_statically() -> None:
    source = """
VESSELS = ("HSI", "SI", "PI", "CI")
def build_features(bdi):
    x = bdi.copy()
    cols = [*VESSELS, "DTI"]
    excluded = {"Date", *cols, "Brent", "Australian_Coal"}
    feats = [z for z in x if z not in excluded]
    return feats
"""
    finding = audit_v62_cti_bug(source, ("Date", "HSI", "SI", "PI", "CI", "DTI", "CTI"))
    assert finding["bug_confirmed"] is True
    assert finding["cti_explicitly_excluded"] is False
    assert AUDIT["v6_2_source_audit"]["generated_feature_list"][0] == "CTI"


def test_corrected_feature_contract_can_never_include_cti_or_raw_levels() -> None:
    corrected = build_pi_h10_features(_synthetic_bdi())
    assert "CTI" not in corrected.feature_names
    assert not {"HSI", "SI", "PI", "CI", "DTI"}.intersection(corrected.feature_names)
    assert corrected.feature_complete_observations == 40


def test_corrected_candidate_uses_all_1679_complete_targets() -> None:
    result = AUDIT["v6_3_corrected"]["result"]
    assert AUDIT["dataset"]["raw_pi_observations"] == 1749
    assert AUDIT["dataset"]["cti_missing_observations"] == 846
    assert result["feature_complete_observations"] == 1689
    assert result["target_complete_observations"] == 1679
    assert result["first_origin_date"] == "2012-10-25"
    assert result["last_origin_date"] == "2019-07-17"


def test_retrospective_folds_are_expanding_and_chronological() -> None:
    folds = AUDIT["v6_3_corrected"]["result"]["folds"]
    assert len(folds) == 4
    train_ends = [date.fromisoformat(fold["train_end"]) for fold in folds]
    assert train_ends == sorted(train_ends)
    assert all(
        date.fromisoformat(fold["train_end"])
        < date.fromisoformat(fold["validation_start"])
        <= date.fromisoformat(fold["validation_end"])
        for fold in folds
    )


def test_target_is_exactly_ten_published_observations_ahead() -> None:
    corrected = build_pi_h10_features(_synthetic_bdi())
    assert HORIZON_SESSIONS == 10
    assert all(
        target == _synthetic_bdi().dates[int(position) + HORIZON_SESSIONS]
        for position, target in zip(
            corrected.source_positions, corrected.target_dates, strict=True
        )
    )


def test_every_nested_boundary_records_the_ten_session_embargo() -> None:
    folds = AUDIT["v6_3_corrected"]["result"]["folds"]
    assert EMBARGO_SESSIONS == 10
    assert {fold["embargo_published_sessions"] for fold in folds} == {10}
    assert AUDIT["v6_3_corrected"]["embargo_published_sessions"] == 10


def test_validation_weighted_ensemble_is_reproducible() -> None:
    generator = np.random.default_rng(26006)
    features = generator.normal(size=(120, 5))
    targets = generator.normal(size=120)
    first = _inner_weights(features[:90], targets[:90], features[100:], targets[100:])
    second = _inner_weights(features[:90], targets[:90], features[100:], targets[100:])
    assert first == second
    assert sum(first.values()) == pytest.approx(1.0)


def test_reused_historical_data_can_never_trigger_promotion() -> None:
    corrected = AUDIT["v6_3_corrected"]
    assert corrected["evaluation_class"] == "RETROSPECTIVE_RESEARCH_ESTIMATE"
    assert corrected["evidence_status"] == "NOT_FRESH_PROMOTION_EVIDENCE"
    assert corrected["promotion_eligible"] is False
    assert corrected["promotion_status"] == "PROMOTION_PENDING_FRESH_EVIDENCE"


@pytest.mark.parametrize("line_ending", [b"\n", b"\r\n"], ids=["LF", "CRLF"])
def test_experimental_registry_status_is_non_serving(line_ending: bytes) -> None:
    registry = load_model_registry()
    candidate = registry.experimental_candidates[0]
    assert candidate.candidate_id == "PANAMAX_PI_H10_V6_3_EXPERIMENTAL"
    assert candidate.candidate_status == "EXPERIMENTAL_RESEARCH_CANDIDATE"
    assert candidate.runtime_serving_enabled is False
    assert candidate.decision_engine_consumption_enabled is False
    assert "previous final-test inspection" in candidate.fresh_evidence_requirement
    assert "Post-2019 Panamax" in candidate.preferred_fresh_data
    assert candidate.cti_excluded is True
    assert candidate.cmo_enabled is False
    evaluation = (ROOT / candidate.evaluation_path).read_bytes()
    # Text integrity uses canonical LF, matching .gitattributes and the Git blob.
    # Exercise either checkout representation without changing any other bytes.
    checkout = evaluation.replace(b"\r\n", b"\n").replace(b"\n", line_ending)
    canonical = checkout.replace(b"\r\n", b"\n")
    assert hashlib.sha256(canonical).hexdigest() == candidate.evaluation_sha256


def test_conformal_interval_reports_measured_coverage_and_shift_warning() -> None:
    probabilistic = AUDIT["v6_3_corrected"]["result"]["probabilistic"]
    assert probabilistic["nominal_coverage"] == 0.8
    assert probabilistic["measured_coverage"] == pytest.approx(0.8895522388)
    assert probabilistic["mean_interval_width_log_return"] == pytest.approx(0.4083247452)
    assert "not an 80% calibration claim" in probabilistic["distribution_shift_warning"]


def test_current_governed_production_research_model_remains_unchanged() -> None:
    registry = load_model_registry()
    assert len(registry.entries) == 1
    current = registry.entries[0]
    assert current.model_id == "gradient-boosting-panamax-pi-h14"
    assert current.horizon_observations == 14
    assert current.promotion_status == "BASELINE_WINNER"
    assert current.artifact_sha256 == (
        "dd70d2507d6c425c37be75e0ef79e2da72adee39ff05fc9ab9fce3ede29b03e5"
    )
