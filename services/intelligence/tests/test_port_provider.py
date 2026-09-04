"""Deterministic tests for the authoritative PPA provider and refresh guards."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from domain.enums import CommodityType, ProvenanceQuality
from domain.port_reference import HandlingClassification, PortReferenceSnapshot
from ports.providers import (
    ParadipPortAuthorityProvider,
    SnapshotRefreshError,
    SourceDriftError,
    load_snapshot,
    normalize_commodity,
    normalize_handling,
)

FIXTURES = Path(__file__).parent / "fixtures"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
RETRIEVED_AT = datetime(2026, 9, 4, 0, 0, tzinfo=UTC)


def parsed_snapshot() -> PortReferenceSnapshot:
    provider = ParadipPortAuthorityProvider()
    return provider.parse(
        (FIXTURES / "paradip_berth_specifications.html").read_text(encoding="utf-8"),
        policy_html=(FIXTURES / "paradip_berthing_policy.html").read_text(encoding="utf-8"),
        retrieved_at=RETRIEVED_AT,
    )


class TestParadipParser:
    def test_fixture_is_authoritative_not_synthetic(self) -> None:
        snapshot = parsed_snapshot()
        assert snapshot.source.provenance.quality_class == ProvenanceQuality.AUTHORITATIVE
        assert snapshot.source.provenance.is_synthetic is False
        assert all(
            berth.provenance.quality_class == ProvenanceQuality.AUTHORITATIVE
            for berth in snapshot.berths
        )

    def test_current_fixture_has_24_derived_records(self) -> None:
        snapshot = parsed_snapshot()
        assert snapshot.record_count == len(snapshot.berths) == 24

    def test_fixture_semantics_match_installed_snapshot_checksum(self) -> None:
        installed = load_snapshot(
            REPOSITORY_ROOT / "data" / "reference" / "ports" / "paradip.json"
        )
        assert parsed_snapshot().source.content_sha256 == installed.source.content_sha256

    def test_source_registry_matches_installed_snapshot(self) -> None:
        installed = load_snapshot(
            REPOSITORY_ROOT / "data" / "reference" / "ports" / "paradip.json"
        )
        registry = json.loads(
            (REPOSITORY_ROOT / "data" / "reference" / "source_registry.json").read_text(
                encoding="utf-8"
            )
        )
        sources = {source["source_id"]: source for source in registry["sources"]}
        berth_source = sources["ppa-berth-specifications"]
        policy_source = sources["ppa-berthing-policy-fy-2026-27-revised"]
        assert berth_source["content_sha256"] == installed.source.content_sha256
        assert policy_source["content_sha256"] == installed.related_sources[0].content_sha256

    def test_current_berth_03_regression(self) -> None:
        berth = parsed_snapshot().berth("PPA-BERTH-03")
        assert berth is not None
        assert berth.source_berth_name == "Berth No. 03(New Coal Import Berth)"
        assert berth.canonical_name == "New Coal Import Berth"
        assert berth.source_commodity == "Coking Coal"
        assert berth.normalized_commodities == (CommodityType.COKING_COAL,)
        assert berth.max_loa_metres == 300
        assert berth.max_beam_metres == 46
        assert berth.max_draft_metres == 16
        assert berth.handling_classification == HandlingClassification.MECHANISED
        assert berth.conditions[0].code == "HIGH_TIDE_BERTHING"

    def test_rowspan_values_are_preserved(self) -> None:
        snapshot = parsed_snapshot()
        berth_08 = snapshot.berth("PPA-BERTH-08")
        terminal_20 = snapshot.berth("PPA-BERTH-20")
        assert berth_08 is not None and terminal_20 is not None
        assert berth_08.source_remarks == "03 (Three) Vessels of total LOA upto 600M"
        assert berth_08.handling_classification == HandlingClassification.MECHANISED
        assert terminal_20.handling_classification == HandlingClassification.PIPELINE

    def test_high_tide_draft_is_not_confused_with_total_loa(self) -> None:
        berth = parsed_snapshot().berth("PPA-BERTH-05")
        assert berth is not None
        assert berth.conditions[0].conditional_max_draft_metres == 16.0

    def test_stable_identifiers_are_unique(self) -> None:
        identifiers = [berth.berth_id for berth in parsed_snapshot().berths]
        assert len(identifiers) == len(set(identifiers))

    def test_all_dimensions_are_positive_or_unknown(self) -> None:
        for berth in parsed_snapshot().berths:
            for value in (
                berth.max_loa_metres,
                berth.max_beam_metres,
                berth.max_draft_metres,
            ):
                assert value is None or value > 0

    def test_source_update_and_retrieval_dates_are_distinct(self) -> None:
        snapshot = parsed_snapshot()
        assert snapshot.source.source_updated_date.isoformat() == "2026-02-23"
        assert snapshot.source.retrieved_at == RETRIEVED_AT
        assert snapshot.source.provenance.effective_date is None

    def test_policy_is_separate_related_provenance(self) -> None:
        source = parsed_snapshot().related_sources[0]
        assert source.source_title == "Berthing Policy"
        assert source.document_title == "Revised Berthing Policy for the FY 2026-27"
        assert source.source_updated_date.isoformat() == "2026-08-14"
        assert source.provenance.effective_date is None

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            ("Coking Coal", (CommodityType.COKING_COAL,)),
            ("Thermal Coal", (CommodityType.THERMAL_COAL,)),
            ("IOP(Iron Ore Pillet)", (CommodityType.IRON_ORE_PELLETS,)),
            ("Iron Ore", ()),
            ("General Cargo(Dry Bulk Cargo)", ()),
        ],
    )
    def test_conservative_commodity_normalization(
        self,
        source: str,
        expected: tuple[CommodityType, ...],
    ) -> None:
        assert normalize_commodity(source) == expected

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            ("Mechanised", HandlingClassification.MECHANISED),
            ("Non-Mechanised", HandlingClassification.NON_MECHANISED),
            ("Pipe Line(Crude Oil)", HandlingClassification.PIPELINE),
            ("Harbour mobile Crane", HandlingClassification.MOBILE_CRANE),
            (None, HandlingClassification.UNKNOWN),
        ],
    )
    def test_handling_normalization(
        self,
        source: str | None,
        expected: HandlingClassification,
    ) -> None:
        assert normalize_handling(source) == expected

    def test_required_table_disappearance_is_drift(self) -> None:
        provider = ParadipPortAuthorityProvider()
        with pytest.raises(SourceDriftError, match="table"):
            provider.parse(
                "<html><body>No table</body></html>",
                policy_html=None,
                retrieved_at=RETRIEVED_AT,
            )

    def test_semantic_column_disappearance_is_drift(self) -> None:
        html = (FIXTURES / "paradip_berth_specifications.html").read_text(encoding="utf-8")
        with pytest.raises(SourceDriftError, match="semantic columns"):
            ParadipPortAuthorityProvider().parse(
                html.replace("COMMODITY", "CARGO"),
                policy_html=None,
                retrieved_at=RETRIEVED_AT,
            )

    def test_invalid_dimension_is_drift(self) -> None:
        html = (FIXTURES / "paradip_berth_specifications.html").read_text(encoding="utf-8")
        with pytest.raises(SourceDriftError, match="invalid LOA"):
            ParadipPortAuthorityProvider().parse(
                html.replace(
                    "<td>300</td><td>46</td><td>16.00</td>",
                    "<td>unknown</td><td>46</td><td>16.00</td>",
                    1,
                ),
                policy_html=None,
                retrieved_at=RETRIEVED_AT,
            )

    def test_critical_berth_disappearance_is_drift(self) -> None:
        html = (FIXTURES / "paradip_berth_specifications.html").read_text(encoding="utf-8")
        html = html.replace("<tr><td>3</td>", "<tr><td>33</td>", 1)
        with pytest.raises(SourceDriftError, match="Critical expected berth"):
            ParadipPortAuthorityProvider().parse(
                html,
                policy_html=None,
                retrieved_at=RETRIEVED_AT,
            )


class TestSafeRefresh:
    def test_malformed_refresh_preserves_previous_snapshot(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        path = tmp_path / "paradip.json"
        previous = parsed_snapshot()
        path.write_text(previous.model_dump_json(indent=2), encoding="utf-8")
        original = path.read_bytes()
        provider = ParadipPortAuthorityProvider()

        def fail_acquisition(*, retrieved_at: datetime | None = None) -> PortReferenceSnapshot:
            del retrieved_at
            raise SourceDriftError("malformed candidate")

        monkeypatch.setattr(provider, "acquire", fail_acquisition)
        with pytest.raises(SnapshotRefreshError, match="previous snapshot preserved"):
            provider.refresh(path)
        assert path.read_bytes() == original
        assert not list(tmp_path.glob("*.tmp"))

    def test_identifier_drift_preserves_previous_snapshot(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        path = tmp_path / "paradip.json"
        previous = parsed_snapshot()
        path.write_text(previous.model_dump_json(indent=2), encoding="utf-8")
        original = path.read_bytes()
        candidate = previous.model_copy(
            update={"berths": previous.berths[:-1], "record_count": previous.record_count - 1}
        )
        provider = ParadipPortAuthorityProvider()
        monkeypatch.setattr(provider, "acquire", lambda: candidate)
        with pytest.raises(SnapshotRefreshError, match="identifier set changed"):
            provider.refresh(path)
        assert path.read_bytes() == original

    def test_valid_candidate_is_atomically_installed(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        path = tmp_path / "paradip.json"
        candidate = parsed_snapshot()
        provider = ParadipPortAuthorityProvider()
        monkeypatch.setattr(provider, "acquire", lambda: candidate)
        installed = provider.refresh(path)
        assert installed == candidate
        assert load_snapshot(path) == candidate
        assert not list(tmp_path.glob("*.tmp"))

    def test_invalid_snapshot_file_is_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "paradip.json"
        path.write_text("{}", encoding="utf-8")
        with pytest.raises(SnapshotRefreshError, match="Invalid Paradip reference snapshot"):
            load_snapshot(path)
