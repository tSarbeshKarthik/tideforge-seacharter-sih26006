"""Offline tests for authoritative DBCT normalization and refresh safety."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from domain.enums import CommodityType, ProvenanceQuality
from domain.terminal_reference import (
    DbctTerminalReferenceSnapshot,
    DepthSemantic,
    LoadingRateSemantic,
)
from ports.dbct import DbctTerminalDataProvider, load_dbct_snapshot
from ports.providers import SnapshotRefreshError, SourceDriftError

FIXTURES = Path(__file__).parent / "fixtures"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
RETRIEVED_AT = datetime(2026, 9, 4, 0, 0, tzinfo=UTC)


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def parsed_snapshot() -> DbctTerminalReferenceSnapshot:
    return DbctTerminalDataProvider().parse(
        requirements_html=fixture_text("dbct_requirements.html"),
        home_html=fixture_text("dbct_home.html"),
        history_html=fixture_text("dbct_history.html"),
        shipping_html=fixture_text("dbct_shipping_documents.html"),
        port_catalog_json=fixture_text("hay_point_port_catalog.json"),
        retrieved_at=RETRIEVED_AT,
    )


class TestDbctParser:
    def test_port_and_terminal_are_distinct_and_nested(self) -> None:
        snapshot = parsed_snapshot()
        assert snapshot.port.port_id == "PORT-HAY-POINT"
        assert snapshot.port.canonical_name == "Port of Hay Point"
        assert snapshot.terminal.terminal_id == "DBCT"
        assert snapshot.terminal.port_id == snapshot.port.port_id

    def test_four_berths_are_normalized_with_unique_ids(self) -> None:
        snapshot = parsed_snapshot()
        identifiers = [berth.berth_id for berth in snapshot.berths]
        assert snapshot.record_count == len(snapshot.berths) == 4
        assert len(identifiers) == len(set(identifiers))

    def test_berth_design_depths_retain_exact_semantics(self) -> None:
        snapshot = parsed_snapshot()
        assert [berth.berth_design_depth_metres for berth in snapshot.berths] == [
            19.6,
            19.6,
            19.0,
            19.0,
        ]
        assert all(
            berth.depth_semantic == DepthSemantic.BERTH_DESIGN_DEPTH for berth in snapshot.berths
        )
        assert all(berth.max_admissible_vessel_draft_metres is None for berth in snapshot.berths)

    def test_channel_and_non_channel_depths_remain_separate(self) -> None:
        snapshot = parsed_snapshot()
        by_semantic = {item.semantic: item for item in snapshot.shared_depth_references}
        assert by_semantic[DepthSemantic.CHANNEL_DEPTH_AT_BERTH].metres == 14.9
        assert by_semantic[DepthSemantic.NON_CHANNEL_MANOEUVRING_DEPTH].metres == 13.1
        assert all(item.source_minimum_qualifier for item in by_semantic.values())
        assert all(item.is_vessel_draft_limit is False for item in by_semantic.values())

    def test_design_vessel_value_is_not_a_legal_dwt_limit(self) -> None:
        reference = parsed_snapshot().design_vessel_reference
        assert reference.tonnes == 220_000
        assert reference.tonnage_basis == "UNSPECIFIED_TONNES"
        assert reference.is_absolute_legal_dwt_limit is False

    def test_shiploader_rates_are_published_equipment_rates(self) -> None:
        loaders = parsed_snapshot().shiploaders
        assert [item.loading_rate_tonnes_per_hour for item in loaders] == [7200, 7600, 8650]
        assert all(
            item.rate_semantic == LoadingRateSemantic.PUBLISHED_EQUIPMENT_LOADING_RATE
            for item in loaders
        )
        assert all(item.is_guaranteed_rate is False for item in loaders)
        assert all(item.is_expected_productivity is False for item in loaders)
        assert all(item.applicable_berth_ids == () for item in loaders)

    def test_only_direct_coking_coal_normalization_is_added(self) -> None:
        terminal = parsed_snapshot().terminal
        assert terminal.source_commodity_terms == ("coking coal",)
        assert terminal.normalized_commodities == (CommodityType.COKING_COAL,)

    def test_all_operational_provenance_is_authoritative_not_synthetic(self) -> None:
        snapshot = parsed_snapshot()
        sources = (snapshot.source, *snapshot.related_sources)
        assert all(
            source.provenance.quality_class == ProvenanceQuality.AUTHORITATIVE for source in sources
        )
        assert all(source.provenance.is_synthetic is False for source in sources)

    def test_unstated_source_dates_remain_unknown(self) -> None:
        snapshot = parsed_snapshot()
        assert snapshot.source.source_updated_date is None
        assert snapshot.related_sources[0].source_updated_date is None
        assert snapshot.related_sources[1].source_updated_date is None
        assert snapshot.related_sources[2].source_updated_date is None
        assert snapshot.related_sources[3].source_updated_date == date(2026, 7, 2)
        assert all(
            source.provenance.effective_date is None
            for source in (snapshot.source, *snapshot.related_sources)
        )

    def test_fixture_semantics_match_installed_snapshot(self) -> None:
        installed = load_dbct_snapshot(REPOSITORY_ROOT / "data/reference/terminals/dbct.json")
        parsed = parsed_snapshot()
        assert parsed.source.content_sha256 == installed.source.content_sha256
        assert [source.content_sha256 for source in parsed.related_sources] == [
            source.content_sha256 for source in installed.related_sources
        ]

    def test_source_registry_matches_installed_snapshot(self) -> None:
        installed = load_dbct_snapshot(REPOSITORY_ROOT / "data/reference/terminals/dbct.json")
        registry = json.loads(
            (REPOSITORY_ROOT / "data/reference/source_registry.json").read_text(encoding="utf-8")
        )
        sources = {source["source_id"]: source for source in registry["sources"]}
        assert sources["dbct-vessel-requirements"]["content_sha256"] == (
            installed.source.content_sha256
        )
        related_ids = (
            "dbct-home-coking-coal",
            "dbct-history-port-hierarchy",
            "dbct-shipping-documents-v7-2",
            "qld-tmr-hay-point-port-procedures",
        )
        assert [sources[source_id]["content_sha256"] for source_id in related_ids] == [
            source.content_sha256 for source in installed.related_sources
        ]

    def test_missing_required_table_is_source_drift(self) -> None:
        with pytest.raises(SourceDriftError, match="source table"):
            DbctTerminalDataProvider().parse(
                requirements_html="<html></html>",
                home_html=fixture_text("dbct_home.html"),
                history_html=fixture_text("dbct_history.html"),
                shipping_html=fixture_text("dbct_shipping_documents.html"),
                port_catalog_json=fixture_text("hay_point_port_catalog.json"),
                retrieved_at=RETRIEVED_AT,
            )

    def test_changed_berth_count_is_source_drift(self) -> None:
        source = fixture_text("dbct_requirements.html").replace("<th>Berth 4</th>", "")
        with pytest.raises(SourceDriftError, match="berth headers"):
            DbctTerminalDataProvider().parse(
                requirements_html=source,
                home_html=fixture_text("dbct_home.html"),
                history_html=fixture_text("dbct_history.html"),
                shipping_html=fixture_text("dbct_shipping_documents.html"),
                port_catalog_json=fixture_text("hay_point_port_catalog.json"),
                retrieved_at=RETRIEVED_AT,
            )

    def test_missing_coking_coal_statement_is_source_drift(self) -> None:
        with pytest.raises(SourceDriftError, match="coking-coal"):
            DbctTerminalDataProvider().parse(
                requirements_html=fixture_text("dbct_requirements.html"),
                home_html="<html><body>coal</body></html>",
                history_html=fixture_text("dbct_history.html"),
                shipping_html=fixture_text("dbct_shipping_documents.html"),
                port_catalog_json=fixture_text("hay_point_port_catalog.json"),
                retrieved_at=RETRIEVED_AT,
            )

    def test_invalid_depth_is_source_drift(self) -> None:
        source = fixture_text("dbct_requirements.html").replace("19.6m LAT", "unknown", 1)
        with pytest.raises(SourceDriftError, match="depth/LAT semantics"):
            DbctTerminalDataProvider().parse(
                requirements_html=source,
                home_html=fixture_text("dbct_home.html"),
                history_html=fixture_text("dbct_history.html"),
                shipping_html=fixture_text("dbct_shipping_documents.html"),
                port_catalog_json=fixture_text("hay_point_port_catalog.json"),
                retrieved_at=RETRIEVED_AT,
            )

    def test_duplicate_identifiers_are_rejected_by_domain_model(self) -> None:
        payload = parsed_snapshot().model_dump()
        payload["berths"][1]["berth_id"] = "DBCT-BERTH-1"
        with pytest.raises(ValidationError, match="identifiers must be unique"):
            DbctTerminalReferenceSnapshot.model_validate(payload)

    def test_source_date_regression_is_rejected(self) -> None:
        previous = parsed_snapshot()
        port_source = previous.related_sources[3].model_copy(
            update={"source_updated_date": date(2026, 7, 1)}
        )
        candidate = previous.model_copy(
            update={"related_sources": (*previous.related_sources[:3], port_source)}
        )
        with pytest.raises(SourceDriftError, match="date regressed"):
            DbctTerminalDataProvider().validate_candidate(candidate, previous)

    def test_critical_related_metadata_disappearance_is_rejected(self) -> None:
        snapshot = parsed_snapshot()
        candidate = snapshot.model_copy(update={"related_sources": snapshot.related_sources[:-1]})
        with pytest.raises(SourceDriftError, match="metadata changed or disappeared"):
            DbctTerminalDataProvider().validate_candidate(candidate)

    def test_loader_rate_semantic_disappearance_is_rejected(self) -> None:
        snapshot = parsed_snapshot()
        changed_loader = snapshot.shiploaders[0].model_copy(
            update={"rate_semantic": "UNSUPPORTED"}
        )
        candidate = snapshot.model_copy(
            update={"shiploaders": (changed_loader, *snapshot.shiploaders[1:])}
        )
        with pytest.raises(SourceDriftError, match="rate semantics disappeared"):
            DbctTerminalDataProvider().validate_candidate(candidate)


class TestDbctSafeRefresh:
    def test_failed_refresh_preserves_previous_snapshot(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        path = tmp_path / "dbct.json"
        previous = parsed_snapshot()
        path.write_text(previous.model_dump_json(indent=2), encoding="utf-8")
        original = path.read_bytes()
        provider = DbctTerminalDataProvider()

        def fail_acquisition(
            *, retrieved_at: datetime | None = None
        ) -> DbctTerminalReferenceSnapshot:
            del retrieved_at
            raise SourceDriftError("malformed candidate")

        monkeypatch.setattr(provider, "acquire", fail_acquisition)
        with pytest.raises(SnapshotRefreshError, match="previous snapshot preserved"):
            provider.refresh(path)
        assert path.read_bytes() == original
        assert not list(tmp_path.glob("*.tmp"))

    def test_valid_candidate_is_atomically_installed(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        path = tmp_path / "dbct.json"
        candidate = parsed_snapshot()
        provider = DbctTerminalDataProvider()
        monkeypatch.setattr(provider, "acquire", lambda: candidate)
        assert provider.refresh(path) == candidate
        assert load_dbct_snapshot(path) == candidate
        assert not list(tmp_path.glob("*.tmp"))

    def test_invalid_snapshot_file_is_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "dbct.json"
        path.write_text("{}", encoding="utf-8")
        with pytest.raises(SnapshotRefreshError, match="Invalid DBCT reference snapshot"):
            load_dbct_snapshot(path)
