"""Offline evidence tests for the installed Mendeley Panamax research artifact."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path

from domain.enums import ProvenanceQuality, VesselSizeClass
from domain.freight_forecasting import (
    DatasetQualityStatus,
    FreightDatasetManifest,
    FreightMeasureType,
    FreightProviderCategory,
    LicenceStatus,
)
from domain.ml_forecasting import TargetDataRights, TargetUseStatus
from domain.provenance import Provenance
from forecasting.runtime import load_model_registry
from forecasting.target_ingestion import import_approved_pi_target

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = ROOT / "data" / "reference" / "freight"
VALIDATION = json.loads(
    (REFERENCE / "mendeley_t76ckh2ygg_v1_validation.json").read_text(encoding="utf-8")
)
ARTIFACT = json.loads(
    (REFERENCE / "panamax_pi_h14_research_artifact.json").read_text(encoding="utf-8")
)


def test_official_mendeley_metadata_and_file_checksum_are_pinned_offline() -> None:
    dataset = VALIDATION["dataset"]
    official = VALIDATION["official_file"]
    assert dataset["title"] == "baltic dry index freight rates47"
    assert dataset["doi"] == "10.17632/t76ckh2ygg.1"
    assert dataset["version"] == 1
    assert dataset["contributor"] == "Bangar Raju Totakura"
    assert dataset["published_at"].startswith("2020-11-09")
    assert dataset["licence_spdx"] == "CC-BY-4.0"
    assert official["filename"] == "edited BDI data1.xls"
    assert official["size_bytes"] == 272896
    assert official["sha256"] == (
        "0689b716f21a10d9510bb6f1739a18c296c1efb8a8c5e4450788e480a15791d4"
    )


def test_received_file_is_registered_as_an_exact_semantic_match() -> None:
    comparison = VALIDATION["comparison"]
    assert VALIDATION["validation_status"] == "EXACT_SEMANTIC_MATCH"
    assert comparison["official_rows"] == comparison["received_rows"] == 1749
    assert comparison["semantic_mismatches"] == 0
    assert comparison["missingness_mismatches"] == 0
    assert VALIDATION["received_file"]["sha256"] == (
        "38f43ae99bbf7e3b65af7ee5470905a5868ddd3752c143fc97087bf82a6d55f9"
    )


def test_index_semantics_are_index_points_and_tanker_columns_are_excluded() -> None:
    semantics = VALIDATION["column_semantics"]
    assert semantics["PI"] == "Baltic Panamax Index"
    assert semantics["CI"] == "Baltic Capesize Index"
    assert semantics["SI"] == "Baltic Supramax Index"
    assert semantics["HSI"] == "Baltic Handysize Index"
    assert semantics["DTI"] == "Baltic Dirty Tanker Index"
    assert semantics["CTI"] == "Baltic Clean Tanker Index"
    assert set(VALIDATION["units"].values()) == {"calendar date", "index points"}
    assert ARTIFACT["excluded_features"] == ["DTI", "CTI", "WTI_DCOILWTICO"]


def test_cc_by_attribution_and_research_only_limit_are_installed() -> None:
    assert "Totakura" in VALIDATION["attribution"]
    assert "CC BY 4.0" in VALIDATION["attribution"]
    assert VALIDATION["use_policy"] == "RESEARCH_EVALUATION_ONLY"
    assert ARTIFACT["dataset"]["licence"] == "CC-BY-4.0"
    assert "not SAIL fixture data" in ARTIFACT["warning"]


def test_cti_nulls_do_not_discard_valid_pi_history_and_reverse_input_is_sorted(
    tmp_path: Path,
) -> None:
    payload = (
        b"Date,HSI,SI,PI,CI,DTI,CTI\n"
        b"\"Jul 03, 2019\",503,903,1003,1503,603,703\n"
        b"\"Jul 02, 2019\",502,902,1002,1502,602,\n"
        b"\"Jul 01, 2019\",501,901,1001,1501,601,\n"
    )
    path = tmp_path / "research.csv"
    path.write_bytes(payload)
    provenance = Provenance(
        source_name="Offline Mendeley-shaped test fixture",
        publisher="TideForge test suite",
        license_class="CC-BY-4.0",
        quality_class=ProvenanceQuality.PUBLIC_THIRD_PARTY,
        is_synthetic=False,
    )
    manifest = FreightDatasetManifest(
        dataset_id="TEST-MENDELEY-PI",
        dataset_version="test-v1",
        title="Offline parser fixture; values are test-only",
        provider_category=FreightProviderCategory.RESEARCH,
        provider_name="TideForge test suite",
        licence_class="CC-BY-4.0",
        licence_status=LicenceStatus.VERIFIED,
        source_reference="test://mendeley-parser",
        imported_at=datetime(2026, 9, 5, tzinfo=UTC),
        observation_period_start=date(2019, 7, 1),
        observation_period_end=date(2019, 7, 3),
        observation_count=3,
        measure_types=(FreightMeasureType.MARKET_INDEX,),
        route_coverage=("MARKET-PANAMAX",),
        vessel_class_coverage=(VesselSizeClass.PANAMAX,),
        is_synthetic=False,
        content_sha256=hashlib.sha256(payload).hexdigest(),
        quality_status=DatasetQualityStatus.VALIDATED_WITH_WARNINGS,
        provenance=provenance,
    )
    rights = TargetDataRights(
        supplied_by="Offline test fixture",
        redistribution_permitted=True,
        intended_use="RESEARCH_EVALUATION_ONLY",
        column_semantics=VALIDATION["column_semantics"],
    )
    imported = import_approved_pi_target(path, manifest=manifest, rights=rights)
    assert imported.authorization.status == TargetUseStatus.RESEARCH_EVALUATION_ONLY
    assert [row.observed_on for row in imported.rows] == sorted(
        row.observed_on for row in imported.rows
    )
    assert len(imported.pi_points) == 3
    assert sum(row.cti is None for row in imported.rows) == 2


def test_development_choices_and_final_holdout_are_frozen_and_recorded() -> None:
    selections = ARTIFACT["development"]["selections"]
    level, returns = selections
    assert level["frozen_feature_variant"] == "EXTERNAL_MACRO"
    assert level["frozen_boost_rounds"] == 80
    assert returns["frozen_feature_variant"] == "PI_HISTORY_ONLY"
    assert returns["frozen_boost_rounds"] == 40
    for evaluation in ARTIFACT["evaluations"].values():
        assert evaluation["final_test_consumed_once"] is True
        assert evaluation["model_metrics"]["observations"] == 56
        assert evaluation["test_start"] == "2019-04-23"
        assert evaluation["test_end"] == "2019-07-31"


def test_model_registry_hashes_artifacts_and_prohibits_route_rate_conversion() -> None:
    registry = load_model_registry()
    assert registry.availability_status == "AVAILABLE"
    entry = registry.entries[0]
    artifact_payload = (ROOT / entry.artifact_path).read_bytes()
    evaluation_payload = (ROOT / entry.evaluation_path).read_bytes()
    assert hashlib.sha256(artifact_payload).hexdigest() == entry.artifact_sha256
    assert hashlib.sha256(evaluation_payload).hexdigest() == entry.evaluation_sha256
    assert entry.promotion_status == "BASELINE_WINNER"
    assert entry.target_use_status == "RESEARCH_EVALUATION_ONLY"
    assert any("route-rate conversion is prohibited" in item for item in entry.limitations)
