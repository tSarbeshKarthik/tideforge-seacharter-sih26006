"""Offline parsing, provenance, drift, and refresh tests for official VPA data."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from domain.enums import CommodityType, ProvenanceQuality
from domain.port_operations import OperationalConditionType, PortSourceLayer
from domain.port_reference import HandlingClassification
from ports import SnapshotRefreshError, SourceDriftError
from ports.visakhapatnam import (
    VPA_COKING_EVIDENCE_SHA256,
    VPA_MARINE_APPROVED_SHA256,
    VisakhapatnamPortAuthorityProvider,
    load_visakhapatnam_snapshot,
)

FIXTURES = Path(__file__).parent / "fixtures"
RETRIEVED_AT = datetime(2026, 9, 4, 12, 0, tzinfo=UTC)


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def parsed_snapshot():  # type: ignore[no-untyped-def]
    return VisakhapatnamPortAuthorityProvider().parse(
        berth_html=fixture_text("vpa_berths.html"),
        business_html=fixture_text("vpa_business.html"),
        marine_content_sha256=VPA_MARINE_APPROVED_SHA256,
        programme_text=fixture_text("vpa_programme.txt"),
        programme_content_sha256=VPA_COKING_EVIDENCE_SHA256,
        retrieved_at=RETRIEVED_AT,
    )


def test_parses_exact_official_26_entry_set() -> None:
    snapshot = parsed_snapshot()
    assert snapshot.record_count == 26
    assert [item.source_sequence for item in snapshot.berths] == list(range(1, 27))
    assert snapshot.port.port_id == "PORT-VISAKHAPATNAM"


def test_vgcb_static_and_current_layers_are_distinct() -> None:
    snapshot = parsed_snapshot()
    berth = snapshot.berth("VPA-BERTH-24")
    overlay = snapshot.overlay("VPA-BERTH-24")
    assert berth is not None and overlay is not None
    assert berth.source_berth_name == "VGCB (PPP)"
    assert berth.source_cargo == "Coal"
    assert berth.normalized_commodities == ()
    assert berth.source_equipment == "fully mechanised Coal terminal"
    assert berth.handling_classification == HandlingClassification.MECHANISED
    assert berth.static_limits.max_loa_metres == 300
    assert berth.static_limits.max_beam_metres is None
    assert berth.static_limits.max_draft_metres == 18.1
    assert overlay.source_layer == PortSourceLayer.CURRENT_OPERATIONAL_RESTRICTION
    assert overlay.current_limits.max_beam_metres == 50
    assert overlay.current_limits.reference_dwt_tonnes == 200_000
    assert overlay.current_limits.is_hard_max_dwt is False


def test_current_overlay_preserves_all_reviewed_vgcb_conditions() -> None:
    overlay = parsed_snapshot().overlay("VPA-BERTH-24")
    assert overlay is not None
    assert {item.condition_type for item in overlay.conditions} == set(
        OperationalConditionType
    )


def test_direct_coking_coal_evidence_is_narrow_and_authoritative() -> None:
    snapshot = parsed_snapshot()
    assert len(snapshot.cargo_evidence) == 1
    evidence = snapshot.cargo_evidence[0]
    assert evidence.berth_id == "VPA-BERTH-24"
    assert evidence.normalized_commodity == CommodityType.COKING_COAL
    assert evidence.source_cargo_term == "COKING COAL"
    assert evidence.provenance.quality_class == ProvenanceQuality.AUTHORITATIVE
    assert evidence.provenance.is_synthetic is False


def test_port_coordinate_is_only_a_port_reference_point() -> None:
    point = parsed_snapshot().port.reference_point
    assert point is not None
    assert point.semantic.value == "PORT_REFERENCE_POINT"
    assert point.latitude == pytest.approx(17.6833333333)
    assert point.longitude == pytest.approx(83.3)
    assert "economic/model reference only" in point.source_description


def test_ambiguous_combined_outer_harbour_row_keeps_limits_unknown() -> None:
    berth = parsed_snapshot().berth("VPA-BERTH-22")
    assert berth is not None
    assert berth.static_limits.max_loa_metres is None
    assert berth.static_limits.max_draft_metres is None
    assert berth.source_remarks is not None


@pytest.mark.parametrize(
    ("replacement", "message"),
    [
        (
            fixture_text("vpa_berths.html")
            .replace("<table>", "<div>", 1)
            .replace("</table>", "</div>", 1),
            "berth table disappeared",
        ),
        (
            fixture_text("vpa_berths.html").replace(
                "<tr><td>1.</td>", "<tr><td>31.</td>", 1
            ),
            "26-entry berth sequence changed",
        ),
        (
            fixture_text("vpa_berths.html").replace("300.00</td><td>18.10", "bad</td><td>18.10"),
            "malformed numeric value",
        ),
    ],
)
def test_static_source_drift_is_rejected(replacement: str, message: str) -> None:
    with pytest.raises(SourceDriftError, match=message):
        VisakhapatnamPortAuthorityProvider().parse(
            berth_html=replacement,
            business_html=fixture_text("vpa_business.html"),
            marine_content_sha256=VPA_MARINE_APPROVED_SHA256,
            programme_text=fixture_text("vpa_programme.txt"),
            programme_content_sha256=VPA_COKING_EVIDENCE_SHA256,
            retrieved_at=RETRIEVED_AT,
        )


def test_changed_scanned_restriction_document_fails_closed() -> None:
    with pytest.raises(SourceDriftError, match="manual transcription review"):
        VisakhapatnamPortAuthorityProvider().parse(
            berth_html=fixture_text("vpa_berths.html"),
            business_html=fixture_text("vpa_business.html"),
            marine_content_sha256="0" * 64,
            programme_text=fixture_text("vpa_programme.txt"),
            programme_content_sha256=VPA_COKING_EVIDENCE_SHA256,
            retrieved_at=RETRIEVED_AT,
        )


def test_disappearing_coking_coal_evidence_is_rejected() -> None:
    with pytest.raises(SourceDriftError, match="no longer establishes coking coal"):
        VisakhapatnamPortAuthorityProvider().parse(
            berth_html=fixture_text("vpa_berths.html"),
            business_html=fixture_text("vpa_business.html"),
            marine_content_sha256=VPA_MARINE_APPROVED_SHA256,
            programme_text=fixture_text("vpa_programme.txt").replace("COKING COAL", "COAL"),
            programme_content_sha256=VPA_COKING_EVIDENCE_SHA256,
            retrieved_at=RETRIEVED_AT,
        )


def test_source_date_regression_is_rejected() -> None:
    provider = VisakhapatnamPortAuthorityProvider()
    previous = parsed_snapshot()
    regressed_sources = tuple(
        source.model_copy(update={"source_updated_date": date(2026, 4, 1)})
        if source.source_updated_date == date(2026, 4, 2)
        else source
        for source in previous.related_sources
    )
    candidate = previous.model_copy(update={"related_sources": regressed_sources})
    with pytest.raises(SourceDriftError, match="source date regressed"):
        provider.validate_candidate(candidate, previous)


def test_failed_refresh_preserves_last_known_valid_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "visakhapatnam.json"
    previous = parsed_snapshot()
    path.write_text(previous.model_dump_json(indent=2), encoding="utf-8")
    original = path.read_bytes()

    def fail_acquisition(*, retrieved_at: datetime | None = None):  # type: ignore[no-untyped-def]
        raise SourceDriftError("offline test failure")

    provider = VisakhapatnamPortAuthorityProvider()
    monkeypatch.setattr(provider, "acquire", fail_acquisition)
    with pytest.raises(SnapshotRefreshError, match="previous snapshot preserved"):
        provider.refresh(path)
    assert path.read_bytes() == original


def test_valid_refresh_atomically_installs_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "visakhapatnam.json"
    candidate = parsed_snapshot()
    provider = VisakhapatnamPortAuthorityProvider()
    monkeypatch.setattr(provider, "acquire", lambda: candidate)
    assert provider.refresh(path) == candidate
    assert load_visakhapatnam_snapshot(path) == candidate
