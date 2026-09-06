"""Frozen-candidate contracts. All generated histories and gate identities are synthetic.

Never open fresh numeric observations or run a fresh evaluation in this suite.
"""

from __future__ import annotations

import hashlib
import json
import pickle
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest
from threadpoolctl import threadpool_limits

from forecasting import panamax_v64 as frozen
from forecasting.runtime import load_model_registry
from forecasting.seacharter_candidate import BdiDataset, _ensemble_predict, _inner_weights, _models
from scripts import freeze_panamax_v64 as freeze_script

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = ROOT / "data/reference/freight"
METADATA = json.loads((REFERENCE / "panamax_pi_h10_v64_frozen.json").read_text())
QUARANTINE = json.loads((REFERENCE / "panamax_fresh_quarantine.json").read_text())


def synthetic_history(count: int = 600) -> BdiDataset:
    """Irregular sessions emphasize that the horizon is observations, not days."""
    positions = np.arange(count, dtype=float)
    return BdiDataset(
        dates=tuple(date(2010, 1, 1) + timedelta(days=int(p) * 2) for p in positions),
        values={
            name: 1000 * np.exp(0.001 * positions + 0.02 * np.sin(positions / (i + 7)))
            for i, name in enumerate(frozen.SOURCES)
        },
        source_sha256="0" * 64,
    )


def synthetic_gate_arguments() -> dict:
    return {
        "candidate_artifact_sha256": "0" * 64,
        "approved_artifact_sha256": "0" * 64,
        "evidence_sha256": "1" * 64,
        "rights_resolved": True,
        "dates_resolved": True,
        "phase_authorized": True,
        "approved_plan_sha256": frozen.fingerprint(frozen.VALIDATION_PLAN),
    }


def test_fresh_metadata_is_quarantined_without_consuming_evidence() -> None:
    assert len(QUARANTINE["files"]) == 3
    assert QUARANTINE["status"] == "QUARANTINED_FRESH_EVIDENCE"
    assert QUARANTINE["rights_status"] == "USAGE_RIGHTS_UNRESOLVED"
    assert not QUARANTINE["fresh_evidence_consumed"]
    assert not QUARANTINE["evaluation_gate_activated"]
    assert not QUARANTINE["raw_redistribution_permitted"]
    assert "not validated chronology" in QUARANTINE["date_warning"]
    for item in QUARANTINE["files"]:
        assert len(item["sha256"]) == 64
        assert item["status"] == "QUARANTINED_FRESH_EVIDENCE"
        assert item["rights_status"] == "USAGE_RIGHTS_UNRESOLVED"


def test_raw_fresh_paths_are_ignored_and_not_tracked() -> None:
    for item in QUARANTINE["files"]:
        relative = f"data/incoming/fresh_validation/{item['filename']}"
        assert subprocess.run(["git", "check-ignore", "-q", relative], cwd=ROOT).returncode == 0
        assert not subprocess.check_output(["git", "ls-files", "--", relative], cwd=ROOT)


def test_quarantine_inspection_never_parses_market_values(tmp_path, monkeypatch) -> None:
    filename = "SYNTHETIC_METADATA_ONLY.csv"
    (tmp_path / filename).write_text(
        "Date,HSI,SI,PI,CI\n2018-01-01,DO_NOT_PARSE,DO_NOT_PARSE,DO_NOT_PARSE,DO_NOT_PARSE\n"
    )
    monkeypatch.setattr(freeze_script, "FILES", (filename,))
    result = freeze_script.quarantine_metadata(tmp_path)
    assert result["files"][0]["tables"][0]["encoded_start"] == "2018-01-01"
    assert not result["fresh_evidence_consumed"]


@pytest.mark.parametrize("invalid", [0.0, -1.0, np.nan])
def test_feature_history_rejects_invalid_index_values(invalid) -> None:
    data = synthetic_history()
    data.values["PI"][80] = invalid
    with pytest.raises(ValueError, match="positive and finite"):
        frozen.feature_matrix(data)


def test_training_rejects_post_cutoff_before_building_features(monkeypatch) -> None:
    data = synthetic_history()
    later = BdiDataset((*data.dates[:-1], date(2019, 8, 1)), data.values, data.source_sha256)
    monkeypatch.setattr(frozen, "feature_matrix", lambda _: pytest.fail("must reject first"))
    with pytest.raises(ValueError, match="Post-2019-07-31"):
        frozen.training_examples(later)


def test_freeze_rejects_unapproved_training_bytes() -> None:
    with pytest.raises(ValueError, match="exact approved Mendeley checksum"):
        frozen.freeze_from_approved_csv(b"SYNTHETIC; not an approved dataset")


@pytest.mark.parametrize("field", ["DTI", "CTI", "CMO", "WTI"])
def test_excluded_fields_cannot_influence_features(field: str) -> None:
    data = synthetic_history()
    expected = frozen.feature_matrix(data)
    data.values[field] = np.full(len(data.dates), np.nan)
    np.testing.assert_array_equal(frozen.feature_matrix(data), expected)
    assert not any(field in name for name in frozen.FEATURES)


def test_four_index_lineage_and_no_raw_levels() -> None:
    assert frozen.SOURCES == ("HSI", "SI", "PI", "CI")
    assert len(frozen.FEATURES) == 28
    assert not set(frozen.SOURCES).intersection(frozen.FEATURES)
    assert frozen.feature_matrix(synthetic_history()).shape == (600, 28)


def test_features_and_baselines_do_not_read_future_values() -> None:
    data = synthetic_history()
    original = frozen.feature_matrix(data)
    baselines = frozen.baseline_predictions(data, np.array([100], dtype=np.int64))
    for values in data.values.values():
        values[101:] *= 50
    np.testing.assert_array_equal(frozen.feature_matrix(data)[:101], original[:101])
    for name, expected in baselines.items():
        np.testing.assert_array_equal(
            frozen.baseline_predictions(data, np.array([100], dtype=np.int64))[name], expected
        )


def test_exact_ten_published_session_target() -> None:
    data = synthetic_history()
    matrix, targets = frozen.training_examples(data)
    assert frozen.HORIZON == 10
    assert len(matrix) == len(targets) == 530
    assert targets[0] == pytest.approx(np.log(data.values["PI"][70] / data.values["PI"][60]))
    assert data.dates[70] - data.dates[60] == timedelta(days=20)


def test_inner_and_outer_folds_purge_overlapping_targets() -> None:
    assert frozen.EMBARGO == 10
    for inner_end, train_end, start, stop in frozen.fold_boundaries(1679):
        assert inner_end - 1 + frozen.HORIZON < inner_end + frozen.EMBARGO
        assert train_end - 1 + frozen.HORIZON < start
        assert start - train_end == 10
        assert train_end - (inner_end + frozen.EMBARGO) == 40
        assert stop - start == 60


def test_frozen_schema_has_literal_fingerprint() -> None:
    assert frozen.FEATURE_FINGERPRINT == (
        "31bba38543c3e8080d7dbba5ca2d2de31604a37aed81a26720aefac3fba2e0b5"
    )
    assert METADATA["ordered_features"] == list(frozen.FEATURES)
    assert METADATA["feature_schema_sha256"] == frozen.FEATURE_FINGERPRINT


def test_ensemble_fit_weights_and_predictions_are_deterministic() -> None:
    matrix = frozen.feature_matrix(synthetic_history(200))[60:]
    targets = np.sin(np.arange(len(matrix)) / 17) * 0.1  # synthetic targets
    runs = []
    with threadpool_limits(limits=1):
        for _ in range(2):
            weights = _inner_weights(matrix[:90], targets[:90], matrix[100:], targets[100:])
            models = {
                name: model.fit(matrix[:90], targets[:90]) for name, model in _models().items()
            }
            runs.append((weights, _ensemble_predict(models, weights, matrix[100:])))
    assert runs[0][0] == runs[1][0]
    assert sum(runs[0][0].values()) == pytest.approx(1)
    np.testing.assert_array_equal(runs[0][1], runs[1][1])


def test_metadata_pins_parameters_versions_cutoff_and_non_serving_status() -> None:
    assert METADATA["candidate_id"] == frozen.CANDIDATE_ID
    assert METADATA["status"] == "FROZEN_PENDING_EXTERNAL_VALIDATION"
    assert METADATA["use_status"] == "RESEARCH_EVALUATION_ONLY"
    assert METADATA["training_cutoff"] == METADATA["last_training_target"] == "2019-07-31"
    assert METADATA["last_training_origin"] == "2019-07-17"
    assert METADATA["training_examples"] == 1679
    assert METADATA["dataset_doi"] == "10.17632/t76ckh2ygg.1"
    assert METADATA["dti_excluded"] and METADATA["cti_excluded"]
    assert METADATA["external_macro_disabled"]
    assert not METADATA["fresh_evidence_consumed"]
    assert not METADATA["runtime_serving"]
    assert not METADATA["decision_engine_consumption"]
    assert METADATA["dependencies"]["scikit-learn"]
    for name, model in _models().items():
        if name == "Ridge":
            assert METADATA["ridge"] == {n: m.get_params(deep=False) for n, m in model.steps}
        else:
            assert METADATA["hyperparameters"][name] == model.get_params(deep=False)


def test_model_and_source_artifact_hashes_are_pinned() -> None:
    artifact = METADATA["model_artifact"]
    assert hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest() == artifact["sha256"]
    for relative, expected in METADATA["code_provenance"]["source_sha256"].items():
        payload = (ROOT / relative).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(payload).hexdigest() == expected


def test_trusted_local_frozen_model_infers_with_only_four_synthetic_indices() -> None:
    artifact = METADATA["model_artifact"]
    payload = (ROOT / artifact["path"]).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == artifact["sha256"]
    bundle = pickle.loads(payload)  # Our checksum-verified, locally trained artifact only.
    assert set(bundle["models"]) == set(METADATA["architecture"])
    assert all(model.n_features_in_ == 28 for model in bundle["models"].values())
    with threadpool_limits(limits=1):
        assert np.isfinite(frozen.predict_latest(bundle, synthetic_history(70)))


def test_inference_rejects_wrong_schema() -> None:
    with pytest.raises(ValueError, match="feature identity"):
        frozen.predict_latest(
            {"candidate_id": frozen.CANDIDATE_ID, "feature_sha256": "bad"}, synthetic_history()
        )


def test_development_evidence_is_old_only_and_never_promotion() -> None:
    development = METADATA["development"]
    assert development["label"] == "DEVELOPMENT_EVIDENCE_ONLY"
    assert development["fold_count"] == 4
    assert development["observations"] == 240
    for fold in development["folds"]:
        assert fold["last_training_target_date"] < fold["origin_start"] <= fold["origin_end"]
        assert fold["origin_end"] < "2019-07-31"
        assert set(fold["baselines"]) == set(frozen.BASELINES)


@pytest.mark.parametrize("requirement", ["rights_resolved", "dates_resolved", "phase_authorized"])
def test_future_gate_fails_closed_without_clearance(tmp_path, monkeypatch, requirement) -> None:
    receipt = tmp_path / "synthetic.consumed.json"
    monkeypatch.setattr(frozen, "EVALUATION_RECEIPT", receipt)
    arguments = synthetic_gate_arguments()
    arguments[requirement] = False
    with pytest.raises(ValueError, match="quarantined"):
        frozen.claim_future_evaluation(**arguments)
    assert not receipt.exists()


@pytest.mark.parametrize("field", ["approved_artifact_sha256", "approved_plan_sha256"])
def test_future_gate_rejects_changed_model_or_plan(tmp_path, monkeypatch, field) -> None:
    receipt = tmp_path / "synthetic.consumed.json"
    monkeypatch.setattr(frozen, "EVALUATION_RECEIPT", receipt)
    arguments = synthetic_gate_arguments()
    arguments[field] = "2" * 64
    with pytest.raises(ValueError, match="mismatch"):
        frozen.claim_future_evaluation(**arguments)
    assert not receipt.exists()


def test_future_gate_is_durable_across_processes_and_segments(tmp_path) -> None:
    receipt = tmp_path / f"{frozen.CANDIDATE_ID}.consumed.json"
    code = (
        "from pathlib import Path; from forecasting import panamax_v64 as f; "
        f"f.EVALUATION_RECEIPT = Path({str(receipt)!r}); "
        f"f.claim_future_evaluation(**{synthetic_gate_arguments()!r})"
    )
    first = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert first.returncode == 0, first.stderr
    second = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert second.returncode != 0
    assert "FileExistsError" in second.stderr
    assert json.loads(receipt.read_text())["status"] == "CONSUMED_BEFORE_EVALUATION"


def test_freeze_metadata_records_unconsumed_checkpoint() -> None:
    # Immutable freeze-time metadata; private later receipts are not test fixtures.
    # Durable one-use behavior is tested separately using isolated synthetic receipts.
    assert not METADATA["evaluation_gate"]["activated"]
    assert not METADATA["evaluation_gate"]["consumed"]
    assert not METADATA["evaluation_gate"]["reset_permitted"]


def test_primary_metric_strict_rule_and_regime_segments_are_predeclared() -> None:
    plan = frozen.VALIDATION_PLAN
    assert plan["primary_metric"] == "MAE_OF_10_SESSION_PI_LOG_RETURN"
    assert plan["required_improvement_percentage"] is None
    assert "strictly lower" in plan["promotion_rule"]
    assert plan["baselines"] == ["zero_return", "historical_mean_return", "momentum_return"]
    assert not plan["pool_segments"]
    assert not plan["model_updates_during_evaluation"]
    assert plan["primary_segment"]["target_before"] == "2020-01-01"
    assert plan["robustness_segment"]["origin_on_or_after"] == "2020-01-01"
    assert METADATA["validation_plan_sha256"] == frozen.fingerprint(plan)


def test_freeze_script_will_not_overwrite_candidate(monkeypatch) -> None:
    monkeypatch.setattr(freeze_script, "quarantine_metadata", lambda _: pytest.fail("refreeze"))
    with pytest.raises(FileExistsError, match="already frozen"):
        freeze_script.main()


def test_existing_serving_and_experimental_registry_are_unchanged() -> None:
    registry = load_model_registry()
    assert len(registry.entries) == 1
    assert registry.entries[0].promotion_status == "BASELINE_WINNER"
    assert registry.entries[0].artifact_sha256 == (
        "dd70d2507d6c425c37be75e0ef79e2da72adee39ff05fc9ab9fce3ede29b03e5"
    )
    assert len(registry.experimental_candidates) == 1
    assert registry.experimental_candidates[0].candidate_id == "PANAMAX_PI_H10_V6_3_EXPERIMENTAL"
