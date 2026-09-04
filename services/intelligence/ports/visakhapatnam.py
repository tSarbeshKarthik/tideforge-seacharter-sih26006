"""Official VPA berth provider with layered current operational restrictions."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import tempfile
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin

from pypdf import PdfReader

from domain.enums import CommodityType, ProvenanceQuality
from domain.port_operations import (
    AuthoritativeBerthReference,
    AuthoritativePortIdentityReference,
    AuthoritativePortSnapshot,
    BerthLimitReference,
    MovementPeriod,
    OperationalCondition,
    OperationalConditionType,
    OperationalRestrictionOverlay,
    PortCargoEvidence,
)
from domain.port_reference import HandlingClassification, ReferenceSource
from domain.provenance import Provenance
from domain.terminal_reference import (
    GeographicReferencePoint,
    ReferencePointSemantic,
)
from ports.providers import (
    PortSourceError,
    SnapshotRefreshError,
    SourceDriftError,
    TableExtractor,
    clean_text,
    expanded_rows,
    fetch_official_bytes,
    fetch_official_text,
    normalize_handling,
)

VPA_BERTHS_URL = "https://vpt.shipping.gov.in/Template/navigateTemplate/gnt/QmVydGhz"
VPA_BUSINESS_URL = "https://vpt.shipping.gov.in/Template/navigateTemplate/gnt/T3VyIEJ1c2luZXNz"
VPA_MARINE_RESTRICTIONS_URL = (
    "https://vpt.shipping.gov.in/admin_assets/uploads/1776252243_periodical_drafts_april2026.pdf"
)
VPA_COKING_EVIDENCE_URL = (
    "https://vpt.shipping.gov.in/admin_assets/uploads/"
    "1788489374_Berthing_Programme_Working__Expected_Vessels_10_4.pdf"
)
VPA_PUBLISHER = "Visakhapatnam Port Authority"
VPA_MARINE_APPROVED_SHA256 = "b3220fbffeed0dd141aa5583f0082e71a88fcdf013b67cf1405430fadc1c450d"
VPA_COKING_EVIDENCE_SHA256 = "770275680b3ae5f2264d1ffcecd6da8b1272d4a657fc8253e2e9a0e11671b81b"
DEFAULT_VISAKHAPATNAM_SNAPSHOT_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "reference" / "ports" / "visakhapatnam.json"
)
_VPA_HOSTS = frozenset({"vpt.shipping.gov.in"})
_HTML_MEDIA_TYPES = frozenset({"text/html", "application/xhtml+xml"})
_PDF_MEDIA_TYPES = frozenset({"application/pdf"})
_EXPECTED_BERTH_IDS = frozenset(f"VPA-BERTH-{number:02d}" for number in range(1, 27))


class _LinkExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if href:
            self._href = href
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((clean_text("".join(self._parts)), html.unescape(self._href)))
            self._href = None
            self._parts = []


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _semantic_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    return _sha256(encoded)


def _visible_text(source_html: str) -> str:
    without_scripts = re.sub(
        r"<(?:script|style)\b.*?</(?:script|style)>",
        " ",
        source_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return clean_text(re.sub(r"<[^>]+>", " ", without_scripts))


def _provenance(
    *,
    source_name: str,
    source_url: str,
    retrieved_at: datetime,
    notes: str,
) -> Provenance:
    return Provenance(
        source_name=source_name,
        source_url=source_url,
        publisher=VPA_PUBLISHER,
        retrieved_at=retrieved_at,
        effective_date=None,
        license_class=None,
        quality_class=ProvenanceQuality.AUTHORITATIVE,
        is_synthetic=False,
        notes=notes,
    )


def _optional_single_number(value: str, *, label: str) -> float | None:
    normalized = clean_text(value)
    if normalized in {"--", "-", ""}:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", normalized) is None:
        if len(re.findall(r"\d+(?:\.\d+)?", normalized)) > 1:
            return None
        raise SourceDriftError(f"{label} has a malformed numeric value: {value!r}")
    number = float(normalized)
    if number <= 0:
        raise SourceDriftError(f"{label} must be positive or unknown.")
    return number


def _normalize_cargo(source_cargo: str) -> tuple[CommodityType, ...]:
    normalized = source_cargo.casefold()
    commodities: list[CommodityType] = []
    if "steam coal" in normalized or "thermal coal" in normalized:
        commodities.append(CommodityType.THERMAL_COAL)
    if re.search(r"\blimestone\b", normalized):
        commodities.append(CommodityType.LIMESTONE)
    return tuple(dict.fromkeys(commodities))


def _canonical_name(source_name: str) -> str:
    return clean_text(re.sub(r"\s*\((?:PPP|BOT)\)\s*", "", source_name, flags=re.I))


def _pdf_text(payload: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(payload))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:  # pypdf exposes multiple parse exceptions across versions
        raise SourceDriftError("Official VPA berthing programme PDF could not be parsed.") from exc


def _source(
    *,
    title: str,
    url: str,
    retrieved_at: datetime,
    content_sha256: str,
    content_scope: str,
    provenance: Provenance,
    document_title: str | None = None,
    source_updated_date: date | None = None,
) -> ReferenceSource:
    return ReferenceSource(
        source_title=title,
        source_url=url,
        document_title=document_title,
        document_url=url if document_title is not None else None,
        source_updated_date=source_updated_date,
        retrieved_at=retrieved_at,
        content_sha256=content_sha256,
        content_scope=content_scope,
        provenance=provenance,
    )


class VisakhapatnamPortAuthorityProvider:
    """Build a generic layered snapshot from official VPA material."""

    provider_name = "VisakhapatnamPortAuthorityProvider"
    provider_version = "1.0.0"
    parser_version = "1.0.0"
    critical_berth_id = "VPA-BERTH-24"

    def acquire(
        self,
        *,
        retrieved_at: datetime | None = None,
    ) -> AuthoritativePortSnapshot:
        acquisition_time = retrieved_at or datetime.now(UTC)
        berth_html = fetch_official_text(
            VPA_BERTHS_URL,
            allowed_hosts=_VPA_HOSTS,
            allowed_media_types=_HTML_MEDIA_TYPES,
        )
        business_html = fetch_official_text(
            VPA_BUSINESS_URL,
            allowed_hosts=_VPA_HOSTS,
            allowed_media_types=_HTML_MEDIA_TYPES,
        )
        marine_pdf = fetch_official_bytes(
            VPA_MARINE_RESTRICTIONS_URL,
            allowed_hosts=_VPA_HOSTS,
            allowed_media_types=_PDF_MEDIA_TYPES,
        )
        programme_pdf = fetch_official_bytes(
            VPA_COKING_EVIDENCE_URL,
            allowed_hosts=_VPA_HOSTS,
            allowed_media_types=_PDF_MEDIA_TYPES,
        )
        return self.parse(
            berth_html=berth_html,
            business_html=business_html,
            marine_content_sha256=_sha256(marine_pdf),
            programme_text=_pdf_text(programme_pdf),
            programme_content_sha256=_sha256(programme_pdf),
            retrieved_at=acquisition_time,
        )

    def parse(
        self,
        *,
        berth_html: str,
        business_html: str,
        marine_content_sha256: str,
        programme_text: str,
        programme_content_sha256: str,
        retrieved_at: datetime,
    ) -> AuthoritativePortSnapshot:
        """Parse live semantic data and checksum-bound scanned restrictions."""
        if marine_content_sha256 != VPA_MARINE_APPROVED_SHA256:
            raise SourceDriftError(
                "Current VPA Marine restriction PDF changed; manual transcription review required."
            )
        if programme_content_sha256 != VPA_COKING_EVIDENCE_SHA256:
            raise SourceDriftError(
                "Approved VPA coking-coal evidence document changed; manual review required."
            )
        self._validate_official_links(berth_html)

        static_provenance = _provenance(
            source_name="VPA Berths / Berth Particulars",
            source_url=VPA_BERTHS_URL,
            retrieved_at=retrieved_at,
            notes=(
                "Official static berth reference. Current Marine restrictions take "
                "precedence wherever their semantics clearly overlap."
            ),
        )
        berths = self._parse_berths(berth_html, static_provenance)

        marine_provenance = _provenance(
            source_name="VPA Marine Restrictions and Allowable Drafts",
            source_url=VPA_MARINE_RESTRICTIONS_URL,
            retrieved_at=retrieved_at,
            notes=(
                "Official Marine Department document dated 02.04.2026. It is image-based; "
                "normalized restrictions are an approved manual transcription bound to "
                "the exact source-file SHA-256."
            ),
        )
        overlay = self._vgcb_overlay(marine_provenance)

        programme_text = clean_text(programme_text)
        if not re.search(r"COKING\s+COAL.*?\[VGCB\]", programme_text, re.IGNORECASE):
            raise SourceDriftError(
                "Official VPA berthing programme no longer establishes coking coal at VGCB."
            )
        if "Friday, September 4, 2026" not in programme_text:
            raise SourceDriftError("Approved VPA berthing-programme date disappeared.")
        programme_provenance = _provenance(
            source_name="VPA Berthing Programme 04-09-2026",
            source_url=VPA_COKING_EVIDENCE_URL,
            retrieved_at=retrieved_at,
            notes=(
                "Official programme provides direct operational evidence of COKING COAL "
                "assigned to VGCB; vessel and quantity details are not normalized."
            ),
        )
        cargo_evidence = PortCargoEvidence(
            evidence_id="VPA-VGCB-COKING-COAL-2026-09-04",
            berth_id=self.critical_berth_id,
            source_cargo_term="COKING COAL",
            normalized_commodity=CommodityType.COKING_COAL,
            source_context="Official VPA berthing programme assigns COKING COAL to [VGCB].",
            provenance=programme_provenance,
        )

        coordinate, business_semantics, business_provenance = self._parse_coordinate(
            business_html,
            retrieved_at,
        )
        static_semantics = [
            {
                "sequence": berth.source_sequence,
                "source_name": berth.source_berth_name,
                "harbour_group": berth.harbour_group,
                "source_cargo": berth.source_cargo,
                "source_equipment": berth.source_equipment,
                "static_limits": berth.static_limits.model_dump(mode="json"),
            }
            for berth in berths
        ]
        static_source = _source(
            title="VPA Berths / Berth Particulars",
            url=VPA_BERTHS_URL,
            retrieved_at=retrieved_at,
            content_sha256=_semantic_hash(static_semantics),
            content_scope="normalized semantic 26-entry VPA berth table",
            provenance=static_provenance,
        )
        marine_source = _source(
            title="VPA Marine Restrictions and Allowable Drafts",
            url=VPA_MARINE_RESTRICTIONS_URL,
            document_title=(
                "Details of the Restrictions and Allowable Drafts of the Vessels "
                "in Inner Harbour and Outer Harbour"
            ),
            source_updated_date=date(2026, 4, 2),
            retrieved_at=retrieved_at,
            content_sha256=marine_content_sha256,
            content_scope="approved checksum-bound operational restriction document",
            provenance=marine_provenance,
        )
        programme_source = _source(
            title="VPA Berthing Programme 04-09-2026",
            url=VPA_COKING_EVIDENCE_URL,
            document_title="VPA Berthing Programme (Working & Expected Vessels) 04-09-2026",
            source_updated_date=date(2026, 9, 4),
            retrieved_at=retrieved_at,
            content_sha256=programme_content_sha256,
            content_scope="coking-coal-at-VGCB operational evidence only",
            provenance=programme_provenance,
        )
        business_source = _source(
            title="VPA Our Business",
            url=VPA_BUSINESS_URL,
            retrieved_at=retrieved_at,
            content_sha256=_semantic_hash(business_semantics),
            content_scope="port identity and economic/model reference coordinate",
            provenance=business_provenance,
        )
        snapshot_hash = _semantic_hash(
            {
                "static": static_source.content_sha256,
                "marine": marine_source.content_sha256,
                "programme": programme_source.content_sha256,
                "business": business_source.content_sha256,
            }
        )
        snapshot = AuthoritativePortSnapshot(
            reference_id=f"vpa-visakhapatnam-2026-09-04-{snapshot_hash[:12]}",
            provider=self.provider_name,
            provider_version=self.provider_version,
            parser_version=self.parser_version,
            created_at=retrieved_at,
            record_count=len(berths),
            port=AuthoritativePortIdentityReference(
                port_id="PORT-VISAKHAPATNAM",
                canonical_name="Visakhapatnam Port",
                authority_name=VPA_PUBLISHER,
                region="Andhra Pradesh",
                country_iso2="IN",
                reference_point=coordinate,
                provenance=business_provenance,
            ),
            static_source=static_source,
            related_sources=(marine_source, programme_source, business_source),
            berths=tuple(berths),
            operational_overlays=(overlay,),
            cargo_evidence=(cargo_evidence,),
        )
        self.validate_candidate(snapshot)
        return snapshot

    @staticmethod
    def _validate_official_links(berth_html: str) -> None:
        extractor = _LinkExtractor()
        extractor.feed(berth_html)
        restriction_links = [
            urljoin(VPA_BERTHS_URL, href)
            for text, href in extractor.links
            if "Restrictions" in text and "allowable drafts" in text
        ]
        if VPA_MARINE_RESTRICTIONS_URL not in restriction_links:
            raise SourceDriftError("Current VPA Marine restriction locator changed or disappeared.")

    @staticmethod
    def _parse_berths(
        berth_html: str,
        provenance: Provenance,
    ) -> list[AuthoritativeBerthReference]:
        extractor = TableExtractor()
        extractor.feed(berth_html)
        target_rows: list[list[str]] | None = None
        for table in extractor.tables:
            rows = expanded_rows(table)
            if any(row[:2] == ["SI. NO.", "BERTH"] for row in rows):
                target_rows = rows
                break
        if target_rows is None:
            raise SourceDriftError("Official VPA berth table disappeared.")

        harbour_group = "INNER_HARBOUR_EAST_QUAY"
        parsed: list[AuthoritativeBerthReference] = []
        for row in target_rows:
            if not row:
                continue
            heading = row[0].casefold()
            if "west quay berths" in heading:
                harbour_group = "INNER_HARBOUR_WEST_QUAY"
                continue
            if "western arm" in heading:
                harbour_group = "INNER_HARBOUR_WESTERN_ARM"
                continue
            if heading == "outer harbour":
                harbour_group = "OUTER_HARBOUR"
                continue
            sequence_match = re.fullmatch(r"(\d+)\.", row[0])
            if sequence_match is None:
                continue
            if len(row) != 7:
                raise SourceDriftError("VPA berth source row changed column structure.")
            sequence = int(sequence_match.group(1))
            source_name = row[1]
            source_cargo = row[5]
            source_equipment = None if row[6] in {"", "--", "-"} else row[6]
            parsed.append(
                AuthoritativeBerthReference(
                    berth_id=f"VPA-BERTH-{sequence:02d}",
                    source_sequence=sequence,
                    source_berth_name=source_name,
                    canonical_name=_canonical_name(source_name),
                    harbour_group=harbour_group,
                    source_cargo=source_cargo,
                    normalized_commodities=_normalize_cargo(source_cargo),
                    source_equipment=source_equipment,
                    handling_classification=normalize_handling(source_equipment),
                    static_limits=BerthLimitReference(
                        max_loa_metres=_optional_single_number(
                            row[2], label=f"VPA berth {sequence} LOA"
                        ),
                        max_draft_metres=_optional_single_number(
                            row[3], label=f"VPA berth {sequence} draft"
                        ),
                        source_loa_text=row[2],
                        source_draft_text=row[3],
                    ),
                    source_remarks=(
                        "Combined source entry has multiple physical berth values; "
                        "ambiguous numeric fields remain unknown."
                        if sequence == 22
                        else None
                    ),
                    provenance=provenance,
                )
            )
        if {berth.source_sequence for berth in parsed} != set(range(1, 27)):
            raise SourceDriftError("Expected VPA 26-entry berth sequence changed.")
        return parsed

    @staticmethod
    def _parse_coordinate(
        business_html: str,
        retrieved_at: datetime,
    ) -> tuple[GeographicReferencePoint, dict[str, object], Provenance]:
        text = _visible_text(business_html)
        match = re.search(
            r"located at\s+(\d{2})0\s+(\d{2})[\u2019']\s*N\s+and\s+"
            r"(\d{2})0\s+(\d{2})[\u2019']\s*E",
            text,
            re.IGNORECASE,
        )
        if match is None:
            raise SourceDriftError("Official VPA port reference coordinate disappeared.")
        latitude = int(match.group(1)) + int(match.group(2)) / 60
        longitude = int(match.group(3)) + int(match.group(4)) / 60
        provenance = _provenance(
            source_name="VPA Our Business",
            source_url=VPA_BUSINESS_URL,
            retrieved_at=retrieved_at,
            notes=(
                "Official port-level location used only as an economic/model reference; "
                "not a berth, pilot, waypoint, or navigational coordinate."
            ),
        )
        semantics: dict[str, object] = {
            "canonical_name": "Visakhapatnam Port",
            "latitude_degrees_minutes": "17 41 N",
            "longitude_degrees_minutes": "83 18 E",
        }
        return (
            GeographicReferencePoint(
                semantic=ReferencePointSemantic.PORT_REFERENCE_POINT,
                latitude=latitude,
                longitude=longitude,
                source_description=(
                    "VPA port-level reference coordinate 17 deg 41 min N, "
                    "83 deg 18 min E; "
                    "economic/model reference only."
                ),
                provenance=provenance,
            ),
            semantics,
            provenance,
        )

    @staticmethod
    def _vgcb_overlay(provenance: Provenance) -> OperationalRestrictionOverlay:
        conditions = (
            OperationalCondition(
                condition_id="VPA-VGCB-TIDE-1M",
                condition_type=OperationalConditionType.TIDE_REQUIREMENT,
                source_text="The current VGCB restriction row states Tide 1.0 m.",
                provenance=provenance,
            ),
            OperationalCondition(
                condition_id="VPA-VGCB-HIGHER-DRAFT-CASE-BY-CASE",
                condition_type=OperationalConditionType.CASE_BY_CASE_HIGHER_DRAFT,
                source_text=(
                    "Higher draft may be permitted on a suitable rising tide on a "
                    "case-to-case basis."
                ),
                provenance=provenance,
            ),
            OperationalCondition(
                condition_id="VPA-OUTER-TWO-PILOTS-DIMENSIONS",
                condition_type=OperationalConditionType.TWO_PILOTS,
                source_text=(
                    "Outer Harbour vessels above 270.0 m LOA or above 42.0 m beam "
                    "are handled with two pilots."
                ),
                loa_trigger_above_metres=270,
                beam_trigger_above_metres=42,
                provenance=provenance,
            ),
            OperationalCondition(
                condition_id="VPA-VGCB-NIGHT-TWO-PILOTS-DWT",
                condition_type=OperationalConditionType.NIGHT_TWO_PILOTS,
                source_text=(
                    "At night, vessels above 75,000 DWT at OB-I, OB-II, and VGCB "
                    "are berthed with two pilots."
                ),
                dwt_trigger_above_tonnes=75_000,
                movement_period=MovementPeriod.NIGHT,
                provenance=provenance,
            ),
            OperationalCondition(
                condition_id="VPA-VGCB-OBI-CLEARANCE",
                condition_type=OperationalConditionType.ADJACENT_BERTH_CLEARANCE,
                source_text=(
                    "Clearance between vessel sterns at VGCB and OB-I must be at least 45.0 m."
                ),
                adjacent_berth_code="OB-I",
                minimum_clearance_metres=45,
                provenance=provenance,
            ),
            OperationalCondition(
                condition_id="VPA-VGCB-OBI-CAPESIZE-INTERACTION",
                condition_type=OperationalConditionType.ADJACENT_CAPESIZE_LOA,
                source_text=(
                    "When a Capesize vessel up to 300 m is at VGCB, only a vessel up "
                    "to 260 m LOA may berth at OB-I, and vice versa."
                ),
                adjacent_berth_code="OB-I",
                capesize_adjacent_max_loa_metres=260,
                provenance=provenance,
            ),
        )
        return OperationalRestrictionOverlay(
            overlay_id="VPA-MARINE-2026-04-02-VGCB",
            berth_id="VPA-BERTH-24",
            source_berth_name="VGCB for 2,00,000DWT",
            current_limits=BerthLimitReference(
                max_loa_metres=300,
                max_beam_metres=50,
                max_draft_metres=18.1,
                reference_dwt_tonnes=200_000,
                is_hard_max_dwt=False,
                tide_requirement_metres=1.0,
                source_loa_text="300.0",
                source_beam_text="50.0",
                source_draft_text="18.1",
                source_dwt_text="VGCB for 2,00,000DWT",
            ),
            conditions=conditions,
            provenance=provenance,
        )

    def validate_candidate(
        self,
        candidate: AuthoritativePortSnapshot,
        previous: AuthoritativePortSnapshot | None = None,
    ) -> None:
        """Reject semantic drift while keeping source layers independent."""
        berth_ids = {berth.berth_id for berth in candidate.berths}
        if berth_ids != _EXPECTED_BERTH_IDS:
            raise SourceDriftError("Unexpected VPA berth identifier set; manual review required.")
        vgcb = candidate.berth(self.critical_berth_id)
        if vgcb is None:
            raise SourceDriftError("Critical VGCB berth disappeared.")
        if (
            vgcb.source_berth_name != "VGCB (PPP)"
            or vgcb.source_cargo != "Coal"
            or vgcb.static_limits.max_loa_metres != 300
            or vgcb.static_limits.max_draft_metres != 18.1
            or vgcb.handling_classification != HandlingClassification.MECHANISED
        ):
            raise SourceDriftError("Critical static VGCB semantics changed.")
        overlay = candidate.overlay(self.critical_berth_id)
        if overlay is None:
            raise SourceDriftError("Current VGCB operational restriction disappeared.")
        limits = overlay.current_limits
        if (
            limits.max_loa_metres != 300
            or limits.max_beam_metres != 50
            or limits.max_draft_metres != 18.1
            or limits.reference_dwt_tonnes != 200_000
            or limits.is_hard_max_dwt
            or limits.tide_requirement_metres != 1.0
        ):
            raise SourceDriftError("Critical current VGCB restriction fields changed.")
        required_conditions = set(OperationalConditionType)
        actual_conditions = {condition.condition_type for condition in overlay.conditions}
        if actual_conditions != required_conditions:
            raise SourceDriftError("Critical VGCB operational conditions disappeared.")
        if not any(
            evidence.berth_id == self.critical_berth_id
            and evidence.normalized_commodity == CommodityType.COKING_COAL
            for evidence in candidate.cargo_evidence
        ):
            raise SourceDriftError("Authoritative VGCB coking-coal evidence disappeared.")
        all_sources = (candidate.static_source, *candidate.related_sources)
        if any(
            source.provenance.quality_class != ProvenanceQuality.AUTHORITATIVE
            or source.provenance.is_synthetic
            for source in all_sources
        ):
            raise SourceDriftError("VPA operational provenance must remain authoritative.")
        if previous is None:
            return
        previous_dates = {
            source.source_title: source.source_updated_date
            for source in (previous.static_source, *previous.related_sources)
        }
        for source in all_sources:
            old_date = previous_dates.get(source.source_title)
            if (
                old_date is not None
                and source.source_updated_date is not None
                and source.source_updated_date < old_date
            ):
                raise SourceDriftError(f"VPA source date regressed for {source.source_title}.")

    def refresh(
        self,
        snapshot_path: Path = DEFAULT_VISAKHAPATNAM_SNAPSHOT_PATH,
    ) -> AuthoritativePortSnapshot:
        """Validate then atomically install the VPA last-known-valid snapshot."""
        previous = load_visakhapatnam_snapshot(snapshot_path) if snapshot_path.exists() else None
        try:
            candidate = self.acquire()
            self.validate_candidate(candidate, previous)
        except (PortSourceError, ValueError) as exc:
            raise SnapshotRefreshError(
                f"Visakhapatnam refresh rejected; previous snapshot preserved: {exc}"
            ) from exc

        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                prefix=f".{snapshot_path.name}.",
                suffix=".tmp",
                dir=snapshot_path.parent,
                delete=False,
            ) as temporary:
                temporary.write(candidate.model_dump_json(indent=2))
                temporary.write("\n")
                temporary.flush()
                os.fsync(temporary.fileno())
                temporary_path = Path(temporary.name)
            load_visakhapatnam_snapshot(temporary_path)
            os.replace(temporary_path, snapshot_path)
        except (OSError, ValueError) as exc:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise SnapshotRefreshError(
                f"Visakhapatnam refresh installation failed; previous snapshot preserved: {exc}"
            ) from exc
        return candidate


def load_visakhapatnam_snapshot(
    path: Path = DEFAULT_VISAKHAPATNAM_SNAPSHOT_PATH,
) -> AuthoritativePortSnapshot:
    """Load and validate the repository's VPA last-known-valid snapshot."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return AuthoritativePortSnapshot.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise SnapshotRefreshError(
            f"Invalid Visakhapatnam reference snapshot at {path}: {exc}"
        ) from exc
