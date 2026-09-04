"""Authoritative DBCT/Port of Hay Point provider and safe snapshot refresh."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TypedDict
from urllib.parse import urljoin, urlparse

from domain.enums import CommodityType, ProvenanceQuality
from domain.port_reference import ReferenceSource
from domain.provenance import Provenance
from domain.terminal_reference import (
    DbctBerthReference,
    DbctTerminalReferenceSnapshot,
    DepthSemantic,
    DesignVesselReference,
    LoadingRateSemantic,
    PortIdentityReference,
    SharedDepthReference,
    ShiploaderReference,
    TerminalIdentityReference,
)
from ports.providers import (
    PortSourceError,
    SnapshotRefreshError,
    SourceDriftError,
    TableExtractor,
    clean_text,
    expanded_rows,
    fetch_official_text,
)

DBCT_REQUIREMENTS_URL = "https://www.dbct.com.au/requirements-for-vessels-at-dbct"
DBCT_HOME_URL = "https://www.dbct.com.au/home"
DBCT_HISTORY_URL = "https://www.dbct.com.au/history"
DBCT_SHIPPING_DOCUMENTS_URL = "https://www.dbct.com.au/shipping-documents"
QUEENSLAND_HAY_POINT_CATALOG_API_URL = (
    "https://www.publications.qld.gov.au/api/3/action/package_show"
    "?id=hay-point-port-procedures-and-information-for-shipping"
)
QUEENSLAND_HAY_POINT_CATALOG_URL = (
    "https://www.publications.qld.gov.au/dataset/"
    "hay-point-port-procedures-and-information-for-shipping"
)
DBCT_PUBLISHER = "Dalrymple Bay Coal Terminal Pty Ltd"
TMR_PUBLISHER = "Queensland Department of Transport and Main Roads"
PORT_PROCEDURES_DOCUMENT_TITLE = (
    "Port Procedures and Information for Shipping \N{EN DASH} Port of Hay Point"
)
DEFAULT_DBCT_SNAPSHOT_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "reference" / "terminals" / "dbct.json"
)
_DBCT_HOSTS = frozenset({"dbct.com.au", "www.dbct.com.au"})
_QUEENSLAND_HOSTS = frozenset({"publications.qld.gov.au", "www.publications.qld.gov.au"})
_HTML_MEDIA_TYPES = frozenset({"text/html", "application/xhtml+xml"})
_JSON_MEDIA_TYPES = frozenset({"application/json", "text/json", "text/plain"})
_BERTH_IDS = tuple(f"DBCT-BERTH-{number}" for number in range(1, 5))


def _visible_text(source_html: str) -> str:
    without_scripts = re.sub(
        r"<(?:script|style)\b.*?</(?:script|style)>",
        " ",
        source_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return clean_text(re.sub(r"<[^>]+>", " ", without_scripts))


def _semantic_hash(value: object) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class _PortCatalogSemantics(TypedDict):
    catalog_title: str
    document_url: str
    updated_date: date


def _parse_number(value: str, *, label: str) -> float:
    match = re.fullmatch(r"\s*([\d,]+(?:\.\d+)?)\s*(?:t|tph)?\s*", value, re.IGNORECASE)
    if match is None:
        raise SourceDriftError(f"{label} no longer has a recognized numeric value: {value!r}")
    parsed = float(match.group(1).replace(",", ""))
    if parsed <= 0:
        raise SourceDriftError(f"{label} must remain positive.")
    return parsed


def _parse_depth(value: str, *, label: str) -> tuple[float, bool]:
    match = re.fullmatch(
        r"\s*(min\.)?\s*(\d+(?:\.\d+)?)\s*m\s+LAT\s*",
        value,
        re.IGNORECASE,
    )
    if match is None:
        raise SourceDriftError(f"{label} lost its depth/LAT semantics: {value!r}")
    depth = float(match.group(2))
    if depth <= 0:
        raise SourceDriftError(f"{label} must remain positive.")
    return depth, match.group(1) is not None


def _tables(source_html: str) -> list[list[list[str]]]:
    extractor = TableExtractor()
    extractor.feed(source_html)
    return [expanded_rows(table) for table in extractor.tables]


def _find_table(source_html: str, first_header: str) -> list[list[str]]:
    for table in _tables(source_html):
        if table and table[0] and table[0][0].casefold() == first_header.casefold():
            return table
    raise SourceDriftError(f"Required {first_header!r} source table disappeared.")


def _row_map(table: list[list[str]]) -> dict[str, list[str]]:
    rows = {row[0].casefold(): row for row in table[1:] if row and row[0]}
    if not rows:
        raise SourceDriftError("Required source table contained no semantic rows.")
    return rows


def _required_row(rows: dict[str, list[str]], label: str, width: int) -> list[str]:
    row = rows.get(label.casefold())
    if row is None:
        raise SourceDriftError(f"Required source semantic {label!r} disappeared.")
    if len(row) != width:
        raise SourceDriftError(f"Source semantic {label!r} changed column structure.")
    return row


def _provenance(
    *,
    source_name: str,
    source_url: str,
    publisher: str,
    retrieved_at: datetime,
    notes: str,
) -> Provenance:
    return Provenance(
        source_name=source_name,
        source_url=source_url,
        publisher=publisher,
        retrieved_at=retrieved_at,
        effective_date=None,
        license_class=None,
        quality_class=ProvenanceQuality.AUTHORITATIVE,
        is_synthetic=False,
        notes=notes,
    )


class DbctTerminalDataProvider:
    """Normalize official DBCT and Queensland port material into one snapshot."""

    provider_name = "DbctTerminalDataProvider"
    provider_version = "1.0.0"
    parser_version = "1.0.0"
    critical_berth_ids = frozenset(_BERTH_IDS)
    critical_shiploader_ids = frozenset(
        {"DBCT-SHIPLOADER-1", "DBCT-SHIPLOADER-2", "DBCT-SHIPLOADER-3"}
    )

    def acquire(self, *, retrieved_at: datetime | None = None) -> DbctTerminalReferenceSnapshot:
        """Fetch all allow-listed official sources into a candidate snapshot."""
        acquisition_time = retrieved_at or datetime.now(UTC)
        requirements_html = fetch_official_text(
            DBCT_REQUIREMENTS_URL,
            allowed_hosts=_DBCT_HOSTS,
            allowed_media_types=_HTML_MEDIA_TYPES,
        )
        home_html = fetch_official_text(
            DBCT_HOME_URL,
            allowed_hosts=_DBCT_HOSTS,
            allowed_media_types=_HTML_MEDIA_TYPES,
        )
        history_html = fetch_official_text(
            DBCT_HISTORY_URL,
            allowed_hosts=_DBCT_HOSTS,
            allowed_media_types=_HTML_MEDIA_TYPES,
        )
        shipping_html = fetch_official_text(
            DBCT_SHIPPING_DOCUMENTS_URL,
            allowed_hosts=_DBCT_HOSTS,
            allowed_media_types=_HTML_MEDIA_TYPES,
        )
        port_catalog_json = fetch_official_text(
            QUEENSLAND_HAY_POINT_CATALOG_API_URL,
            allowed_hosts=_QUEENSLAND_HOSTS,
            allowed_media_types=_JSON_MEDIA_TYPES,
        )
        return self.parse(
            requirements_html=requirements_html,
            home_html=home_html,
            history_html=history_html,
            shipping_html=shipping_html,
            port_catalog_json=port_catalog_json,
            retrieved_at=acquisition_time,
        )

    def parse(
        self,
        *,
        requirements_html: str,
        home_html: str,
        history_html: str,
        shipping_html: str,
        port_catalog_json: str,
        retrieved_at: datetime,
    ) -> DbctTerminalReferenceSnapshot:
        """Parse semantic source structures without relying on CSS presentation."""
        wharf_table = _find_table(requirements_html, "Wharf Details")
        loader_table = _find_table(requirements_html, "Shiploader Details")
        berth_names = wharf_table[0][1:]
        if berth_names != [f"Berth {number}" for number in range(1, 5)]:
            raise SourceDriftError("The four expected DBCT berth headers changed.")
        wharf_rows = _row_map(wharf_table)
        design_tonnage_row = _required_row(wharf_rows, "Design Vessel Maximum", 5)
        design_depth_row = _required_row(wharf_rows, "Design Depth at Berth", 5)
        channel_depth_row = _required_row(wharf_rows, "Channel Depth at Berth", 5)
        manoeuvring_depth_row = _required_row(
            wharf_rows,
            "Non Channel Maneuvering Depth",
            5,
        )

        design_tonnages = {
            _parse_number(value, label="Design Vessel Maximum") for value in design_tonnage_row[1:]
        }
        if len(design_tonnages) != 1:
            raise SourceDriftError("Design Vessel Maximum is no longer common to all berths.")
        design_tonnage = design_tonnages.pop()

        requirements_provenance = _provenance(
            source_name="Requirements for Vessels at DBCT",
            source_url=DBCT_REQUIREMENTS_URL,
            publisher=DBCT_PUBLISHER,
            retrieved_at=retrieved_at,
            notes=(
                "Official DBCT technical table. Design depths are not vessel-draft "
                "limits, and Design Vessel Maximum is not promoted to a legal DWT limit."
            ),
        )

        berths: list[DbctBerthReference] = []
        for number, (source_name, depth_text) in enumerate(
            zip(berth_names, design_depth_row[1:], strict=True),
            start=1,
        ):
            depth, minimum_qualifier = _parse_depth(
                depth_text,
                label=f"{source_name} Design Depth at Berth",
            )
            if minimum_qualifier:
                raise SourceDriftError(
                    "Berth design depth unexpectedly gained a minimum qualifier."
                )
            berths.append(
                DbctBerthReference(
                    berth_id=f"DBCT-BERTH-{number}",
                    source_berth_name=source_name,
                    canonical_name=f"DBCT {source_name}",
                    berth_design_depth_metres=depth,
                    source_remarks="Source semantic: Design Depth at Berth.",
                    provenance=requirements_provenance,
                )
            )

        channel_values = {
            _parse_depth(value, label="Channel Depth at Berth") for value in channel_depth_row[1:]
        }
        manoeuvring_values = {
            _parse_depth(value, label="Non Channel Maneuvering Depth")
            for value in manoeuvring_depth_row[1:]
        }
        if len(channel_values) != 1 or len(manoeuvring_values) != 1:
            raise SourceDriftError(
                "Shared DBCT depth references are no longer common to all berths."
            )
        channel_depth, channel_is_minimum = channel_values.pop()
        manoeuvring_depth, manoeuvring_is_minimum = manoeuvring_values.pop()
        if not channel_is_minimum or not manoeuvring_is_minimum:
            raise SourceDriftError("A shared DBCT depth reference lost its minimum qualifier.")

        loader_names = loader_table[0][1:]
        if loader_names != [f"Shiploader {number}" for number in range(1, 4)]:
            raise SourceDriftError("The expected DBCT shiploader headers changed.")
        loader_rows = _row_map(loader_table)
        loading_rate_row = _required_row(loader_rows, "Loading Rate", 4)
        shiploaders = tuple(
            ShiploaderReference(
                shiploader_id=f"DBCT-SHIPLOADER-{number}",
                source_name=source_name,
                loading_rate_tonnes_per_hour=_parse_number(
                    rate_text,
                    label=f"{source_name} Loading Rate",
                ),
                rate_semantic=LoadingRateSemantic.PUBLISHED_EQUIPMENT_LOADING_RATE,
                applicable_berth_ids=(),
                provenance=requirements_provenance,
            )
            for number, (source_name, rate_text) in enumerate(
                zip(loader_names, loading_rate_row[1:], strict=True),
                start=1,
            )
        )

        home_text = _visible_text(home_html)
        if "coking coal" not in home_text.casefold():
            raise SourceDriftError("DBCT's direct coking-coal source statement disappeared.")
        history_text = _visible_text(history_html)
        if not all(
            term.casefold() in history_text.casefold()
            for term in ("Dalrymple Bay Coal Terminal", "Port of Hay Point")
        ):
            raise SourceDriftError("The official DBCT/Port of Hay Point hierarchy disappeared.")

        booklet_link_match = re.search(
            r'href=["\']([^"\']*DBCT_Terminal-Information-Booklet_V72\.pdf)["\']',
            shipping_html,
            re.IGNORECASE,
        )
        if booklet_link_match is None:
            raise SourceDriftError(
                "The official DBCT Terminal Information Booklet locator disappeared."
            )
        booklet_url = urljoin(
            DBCT_SHIPPING_DOCUMENTS_URL,
            html.unescape(booklet_link_match.group(1)),
        )
        if urlparse(booklet_url).hostname not in _DBCT_HOSTS:
            raise SourceDriftError("The DBCT booklet locator no longer uses the official host.")

        port_catalog = self._parse_port_catalog(port_catalog_json)
        port_updated_date = port_catalog["updated_date"]
        port_document_url = port_catalog["document_url"]

        requirements_semantics = {
            "berths": [
                {
                    "name": berth.source_berth_name,
                    "design_depth_metres": berth.berth_design_depth_metres,
                    "datum": berth.depth_datum,
                }
                for berth in berths
            ],
            "design_vessel_maximum_tonnes": design_tonnage,
            "channel_depth_min_metres_lat": channel_depth,
            "non_channel_manoeuvring_depth_min_metres_lat": manoeuvring_depth,
            "shiploaders": [
                {
                    "name": loader.source_name,
                    "loading_rate_tonnes_per_hour": loader.loading_rate_tonnes_per_hour,
                }
                for loader in shiploaders
            ],
        }
        requirements_source = ReferenceSource(
            source_title="Requirements for Vessels at DBCT",
            source_url=DBCT_REQUIREMENTS_URL,
            source_updated_date=None,
            retrieved_at=retrieved_at,
            content_sha256=_semantic_hash(requirements_semantics),
            content_scope="normalized semantic DBCT wharf and shiploader tables",
            provenance=requirements_provenance,
        )

        home_provenance = _provenance(
            source_name="DBCT Home",
            source_url=DBCT_HOME_URL,
            publisher=DBCT_PUBLISHER,
            retrieved_at=retrieved_at,
            notes="Official DBCT source explicitly describes coking-coal handling.",
        )
        home_source = ReferenceSource(
            source_title="DBCT Home",
            source_url=DBCT_HOME_URL,
            source_updated_date=None,
            retrieved_at=retrieved_at,
            content_sha256=_semantic_hash({"supports_coking_coal": True}),
            content_scope="normalized semantic coking-coal capability statement",
            provenance=home_provenance,
        )
        history_provenance = _provenance(
            source_name="DBCT History",
            source_url=DBCT_HISTORY_URL,
            publisher=DBCT_PUBLISHER,
            retrieved_at=retrieved_at,
            notes="Official DBCT source establishes the terminal and Port of Hay Point hierarchy.",
        )
        history_source = ReferenceSource(
            source_title="DBCT History",
            source_url=DBCT_HISTORY_URL,
            source_updated_date=None,
            retrieved_at=retrieved_at,
            content_sha256=_semantic_hash(
                {
                    "port": "Port of Hay Point",
                    "terminal": "Dalrymple Bay Coal Terminal",
                }
            ),
            content_scope="normalized semantic port/terminal hierarchy statement",
            provenance=history_provenance,
        )
        shipping_provenance = _provenance(
            source_name="DBCT Shipping Documents",
            source_url=DBCT_SHIPPING_DOCUMENTS_URL,
            publisher=DBCT_PUBLISHER,
            retrieved_at=retrieved_at,
            notes=(
                "Official locator for the DBCT Terminal Information Booklet; the booklet "
                "is retained as related provenance and not silently merged into parsed facts."
            ),
        )
        shipping_source = ReferenceSource(
            source_title="DBCT Shipping Documents",
            source_url=DBCT_SHIPPING_DOCUMENTS_URL,
            document_title="DBCT P/L Terminal Information Booklet V7.2",
            document_url=booklet_url,
            source_updated_date=None,
            retrieved_at=retrieved_at,
            content_sha256=_semantic_hash(
                {
                    "document_title": "DBCT P/L Terminal Information Booklet V7.2",
                    "document_url": booklet_url,
                }
            ),
            content_scope="normalized semantic current terminal-booklet listing",
            provenance=shipping_provenance,
        )
        port_provenance = _provenance(
            source_name="Hay Point: Port Procedures and Information for Shipping",
            source_url=QUEENSLAND_HAY_POINT_CATALOG_URL,
            publisher=TMR_PUBLISHER,
            retrieved_at=retrieved_at,
            notes=(
                "Queensland Government catalog metadata establishes the Port of Hay Point "
                "identity and current port-procedures document."
            ),
        )
        port_source = ReferenceSource(
            source_title="Hay Point: Port Procedures and Information for Shipping",
            source_url=QUEENSLAND_HAY_POINT_CATALOG_URL,
            document_title=PORT_PROCEDURES_DOCUMENT_TITLE,
            document_url=port_document_url,
            source_updated_date=port_updated_date,
            retrieved_at=retrieved_at,
            content_sha256=_semantic_hash(port_catalog),
            content_scope="normalized Queensland Government catalog metadata",
            provenance=port_provenance,
        )

        all_berth_ids = tuple(berth.berth_id for berth in berths)
        snapshot_semantics = {
            "requirements": requirements_source.content_sha256,
            "home": home_source.content_sha256,
            "history": history_source.content_sha256,
            "shipping": shipping_source.content_sha256,
            "port_catalog": port_source.content_sha256,
        }
        snapshot_hash = _semantic_hash(snapshot_semantics)
        snapshot = DbctTerminalReferenceSnapshot(
            reference_id=(f"dbct-hay-point-{port_updated_date.isoformat()}-{snapshot_hash[:12]}"),
            provider=self.provider_name,
            provider_version=self.provider_version,
            parser_version=self.parser_version,
            created_at=retrieved_at,
            record_count=len(berths),
            port=PortIdentityReference(provenance=port_provenance),
            terminal=TerminalIdentityReference(
                source_commodity_terms=("coking coal",),
                normalized_commodities=(CommodityType.COKING_COAL,),
                provenance=home_provenance,
            ),
            source=requirements_source,
            related_sources=(home_source, history_source, shipping_source, port_source),
            berths=tuple(berths),
            shared_depth_references=(
                SharedDepthReference(
                    depth_id="DBCT-CHANNEL-DEPTH-AT-BERTH",
                    semantic=DepthSemantic.CHANNEL_DEPTH_AT_BERTH,
                    source_label="Channel Depth at Berth",
                    metres=channel_depth,
                    source_minimum_qualifier=channel_is_minimum,
                    applicable_berth_ids=all_berth_ids,
                    provenance=requirements_provenance,
                ),
                SharedDepthReference(
                    depth_id="DBCT-NON-CHANNEL-MANOEUVRING-DEPTH",
                    semantic=DepthSemantic.NON_CHANNEL_MANOEUVRING_DEPTH,
                    source_label="Non Channel Maneuvering Depth",
                    metres=manoeuvring_depth,
                    source_minimum_qualifier=manoeuvring_is_minimum,
                    applicable_berth_ids=all_berth_ids,
                    provenance=requirements_provenance,
                ),
            ),
            design_vessel_reference=DesignVesselReference(
                tonnes=design_tonnage,
                applicable_berth_ids=all_berth_ids,
                provenance=requirements_provenance,
            ),
            shiploaders=shiploaders,
        )
        self.validate_candidate(snapshot)
        return snapshot

    @staticmethod
    def _parse_port_catalog(port_catalog_json: str) -> _PortCatalogSemantics:
        try:
            payload = json.loads(port_catalog_json)
        except json.JSONDecodeError as exc:
            raise SourceDriftError("Queensland port catalog returned malformed JSON.") from exc
        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise SourceDriftError("Queensland port catalog did not return a successful result.")
        result = payload.get("result")
        if not isinstance(result, dict):
            raise SourceDriftError("Queensland port catalog result disappeared.")
        if result.get("title") != "Hay Point: Port Procedures and Information for Shipping":
            raise SourceDriftError("Queensland Port of Hay Point catalog title changed.")
        organization = result.get("organization")
        if (
            not isinstance(organization, dict)
            or organization.get("title") != "Transport and Main Roads"
        ):
            raise SourceDriftError(
                "Queensland Transport and Main Roads authority metadata disappeared."
            )
        notes = result.get("notes")
        if not isinstance(notes, str) or "Port of Hay Point" not in notes:
            raise SourceDriftError("Port of Hay Point identity disappeared from catalog metadata.")
        resources = result.get("resources")
        if not isinstance(resources, list):
            raise SourceDriftError("Port-procedures resource list disappeared.")
        resource = next(
            (
                item
                for item in resources
                if isinstance(item, dict)
                and item.get("name") == PORT_PROCEDURES_DOCUMENT_TITLE
                and item.get("format") == "PDF"
            ),
            None,
        )
        if resource is None:
            raise SourceDriftError("Current Port of Hay Point procedures PDF disappeared.")
        document_url = resource.get("url")
        last_modified = resource.get("last_modified")
        if not isinstance(document_url, str) or not isinstance(last_modified, str):
            raise SourceDriftError("Port-procedures locator or modification date disappeared.")
        if urlparse(document_url).hostname not in _QUEENSLAND_HOSTS:
            raise SourceDriftError("Port-procedures document no longer uses the official host.")
        try:
            updated_date = datetime.fromisoformat(last_modified.replace("Z", "+00:00")).date()
        except ValueError as exc:
            raise SourceDriftError("Port-procedures modification date is malformed.") from exc
        return {
            "catalog_title": str(result["title"]),
            "document_url": document_url,
            "updated_date": updated_date,
        }

    def validate_candidate(
        self,
        candidate: DbctTerminalReferenceSnapshot,
        previous: DbctTerminalReferenceSnapshot | None = None,
    ) -> None:
        """Enforce critical semantic structures and reject unexpected drift."""
        berth_ids = {berth.berth_id for berth in candidate.berths}
        if berth_ids != self.critical_berth_ids:
            raise SourceDriftError(
                f"Unexpected DBCT berth set: {sorted(berth_ids)}; manual review required."
            )
        loader_ids = {loader.shiploader_id for loader in candidate.shiploaders}
        if loader_ids != self.critical_shiploader_ids:
            raise SourceDriftError(
                f"Unexpected DBCT shiploader set: {sorted(loader_ids)}; manual review required."
            )
        expected_related_titles = {
            "DBCT Home",
            "DBCT History",
            "DBCT Shipping Documents",
            "Hay Point: Port Procedures and Information for Shipping",
        }
        actual_related_titles = {source.source_title for source in candidate.related_sources}
        if actual_related_titles != expected_related_titles:
            raise SourceDriftError(
                "Critical DBCT/Hay Point related-source metadata changed or disappeared."
            )
        all_sources = (candidate.source, *candidate.related_sources)
        if any(
            source.provenance.quality_class != ProvenanceQuality.AUTHORITATIVE
            or source.provenance.is_synthetic
            for source in all_sources
        ):
            raise SourceDriftError("DBCT operational reference provenance must be authoritative.")
        if candidate.terminal.normalized_commodities != (CommodityType.COKING_COAL,):
            raise SourceDriftError("The conservative DBCT coking-coal normalization changed.")
        if any(
            loader.rate_semantic != LoadingRateSemantic.PUBLISHED_EQUIPMENT_LOADING_RATE
            for loader in candidate.shiploaders
        ):
            raise SourceDriftError("DBCT shiploader rate semantics disappeared.")
        semantics = {item.semantic for item in candidate.shared_depth_references}
        if semantics != {
            DepthSemantic.CHANNEL_DEPTH_AT_BERTH,
            DepthSemantic.NON_CHANNEL_MANOEUVRING_DEPTH,
        }:
            raise SourceDriftError("Required shared DBCT depth semantics disappeared.")
        if candidate.design_vessel_reference.is_absolute_legal_dwt_limit:
            raise SourceDriftError(
                "Design vessel reference was promoted to an unsupported hard limit."
            )
        if previous is None:
            return
        port_source_title = "Hay Point: Port Procedures and Information for Shipping"
        previous_port_source = next(
            (
                source
                for source in previous.related_sources
                if source.source_title == port_source_title
            ),
            None,
        )
        candidate_port_source = next(
            (
                source
                for source in candidate.related_sources
                if source.source_title == port_source_title
            ),
            None,
        )
        if previous_port_source is None or candidate_port_source is None:
            raise SourceDriftError("Critical Port of Hay Point source metadata disappeared.")
        old_date = previous_port_source.source_updated_date
        new_date = candidate_port_source.source_updated_date
        if old_date is not None and new_date is not None and new_date < old_date:
            raise SourceDriftError("Port of Hay Point source date regressed.")

    def refresh(
        self,
        snapshot_path: Path = DEFAULT_DBCT_SNAPSHOT_PATH,
    ) -> DbctTerminalReferenceSnapshot:
        """Validate then atomically replace the last-known-valid DBCT snapshot."""
        previous = load_dbct_snapshot(snapshot_path) if snapshot_path.exists() else None
        try:
            candidate = self.acquire()
            self.validate_candidate(candidate, previous)
        except (PortSourceError, ValueError) as exc:
            raise SnapshotRefreshError(
                f"DBCT refresh rejected; previous snapshot preserved: {exc}"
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
            load_dbct_snapshot(temporary_path)
            os.replace(temporary_path, snapshot_path)
        except (OSError, ValueError) as exc:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise SnapshotRefreshError(
                f"DBCT refresh installation failed; previous snapshot preserved: {exc}"
            ) from exc
        return candidate


def load_dbct_snapshot(
    path: Path = DEFAULT_DBCT_SNAPSHOT_PATH,
) -> DbctTerminalReferenceSnapshot:
    """Load and validate the repository's DBCT last-known-valid snapshot."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return DbctTerminalReferenceSnapshot.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise SnapshotRefreshError(f"Invalid DBCT reference snapshot at {path}: {exc}") from exc
