"""Authoritative port-reference providers and safe snapshot refresh support."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import ssl
import tempfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import certifi

from domain.enums import CommodityType, ProvenanceQuality
from domain.port_reference import (
    BerthCondition,
    BerthConditionCode,
    BerthReference,
    HandlingClassification,
    PortReferenceSnapshot,
    ReferenceSource,
)
from domain.provenance import Provenance

PPA_BERTH_SOURCE_URL = "https://paradipport.gov.in/berth-specifications/"
PPA_POLICY_SOURCE_URL = "https://paradipport.gov.in/berthing-policy/"
PPA_PUBLISHER = "Paradip Port Authority"
DEFAULT_SNAPSHOT_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "reference" / "ports" / "paradip.json"
)


class PortSourceError(RuntimeError):
    """The official source could not be acquired or interpreted safely."""


class SourceDriftError(PortSourceError):
    """The official source no longer satisfies semantic integrity guards."""


class SnapshotRefreshError(RuntimeError):
    """A candidate snapshot failed validation and was not installed."""


class PortDataProvider(Protocol):
    """Boundary between live port sources and deterministic runtime data."""

    def acquire(self, *, retrieved_at: datetime | None = None) -> PortReferenceSnapshot:
        """Acquire and normalize a candidate authoritative snapshot."""


@dataclass(frozen=True)
class _Cell:
    text: str
    rowspan: int
    colspan: int


class TableExtractor(HTMLParser):
    """Small dependency-free table extractor with rowspan/colspan support."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[_Cell]]] = []
        self._table_depth = 0
        self._rows: list[list[_Cell]] | None = None
        self._row: list[_Cell] | None = None
        self._cell_parts: list[str] | None = None
        self._cell_rowspan = 1
        self._cell_colspan = 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "table":
            self._table_depth += 1
            if self._table_depth == 1:
                self._rows = []
        elif self._table_depth == 1 and tag == "tr":
            self._row = []
        elif self._table_depth == 1 and tag in {"td", "th"} and self._row is not None:
            self._cell_parts = []
            self._cell_rowspan = _positive_span(attributes.get("rowspan"))
            self._cell_colspan = _positive_span(attributes.get("colspan"))
        elif self._cell_parts is not None and tag in {"br", "p", "div", "li"}:
            self._cell_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell_parts is not None and self._row is not None:
            self._row.append(
                _Cell(
                    text=clean_text("".join(self._cell_parts)),
                    rowspan=self._cell_rowspan,
                    colspan=self._cell_colspan,
                )
            )
            self._cell_parts = None
        elif tag == "tr" and self._table_depth == 1 and self._row is not None:
            if self._rows is not None:
                self._rows.append(self._row)
            self._row = None
        elif tag == "table" and self._table_depth > 0:
            if self._table_depth == 1 and self._rows is not None:
                self.tables.append(self._rows)
                self._rows = None
            self._table_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._cell_parts is not None:
            self._cell_parts.append(data)


def _positive_span(value: str | None) -> int:
    try:
        parsed = int(value) if value is not None else 1
    except ValueError:
        return 1
    return max(parsed, 1)


def clean_text(value: str) -> str:
    return " ".join(html.unescape(value).replace("\xa0", " ").split())


def expanded_rows(rows: list[list[_Cell]]) -> list[list[str]]:
    active: dict[int, tuple[str, int]] = {}
    expanded: list[list[str]] = []
    for row in rows:
        occupied = {column: value for column, (value, _) in active.items()}
        next_active = {
            column: (value, remaining - 1)
            for column, (value, remaining) in active.items()
            if remaining > 1
        }
        column = 0
        for cell in row:
            while column in occupied:
                column += 1
            for offset in range(cell.colspan):
                target = column + offset
                occupied[target] = cell.text
                if cell.rowspan > 1:
                    next_active[target] = (cell.text, cell.rowspan - 1)
            column += cell.colspan
        active = next_active
        if occupied:
            expanded.append([occupied.get(index, "") for index in range(max(occupied) + 1)])
    return expanded


def _parse_page_updated_date(source_text: str) -> date | None:
    match = re.search(
        r"Last\s+updated\s+on\s*:\s*(\d{1,2}\s+[A-Za-z]+,?\s+\d{4})",
        clean_text(re.sub(r"<[^>]+>", " ", source_text)),
        flags=re.IGNORECASE,
    )
    if match is None:
        return None
    normalized = match.group(1).replace(",", "")
    try:
        return datetime.strptime(normalized, "%d %B %Y").date()
    except ValueError as exc:
        raise SourceDriftError(f"Unrecognized source update date: {match.group(1)!r}") from exc


def _parse_positive_number(value: str, field: str, sequence: int) -> float | None:
    normalized = value.strip()
    if not normalized:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", normalized) is None:
        raise SourceDriftError(f"Record {sequence} has an invalid {field} dimension: {value!r}.")
    parsed = float(normalized)
    if parsed <= 0:
        raise SourceDriftError(f"Record {sequence} has a non-positive {field} dimension.")
    return parsed


def normalize_commodity(source_text: str) -> tuple[CommodityType, ...]:
    """Map only source terms with a supported unambiguous canonical meaning."""
    normalized = re.sub(r"[^a-z0-9]+", " ", source_text.casefold()).strip()
    mappings: dict[str, tuple[CommodityType, ...]] = {
        "coking coal": (CommodityType.COKING_COAL,),
        "thermal coal": (CommodityType.THERMAL_COAL,),
        "iop iron ore pillet": (CommodityType.IRON_ORE_PELLETS,),
    }
    return mappings.get(normalized, ())


def normalize_handling(source_text: str | None) -> HandlingClassification:
    """Normalize only handling descriptions stated by the source."""
    if not source_text:
        return HandlingClassification.UNKNOWN
    normalized = source_text.casefold()
    if "non-mechan" in normalized:
        return HandlingClassification.NON_MECHANISED
    if "pipe line" in normalized or "pipeline" in normalized:
        return HandlingClassification.PIPELINE
    if "mobile crane" in normalized:
        return HandlingClassification.MOBILE_CRANE
    if "mechanised" in normalized or "mechanized" in normalized:
        return HandlingClassification.MECHANISED
    return HandlingClassification.UNKNOWN


def _canonical_name(source_name: str) -> str:
    match = re.fullmatch(r"Berth\s+No\.\s*\d+\s*\((.+)\)", source_name, re.IGNORECASE)
    return clean_text(match.group(1)) if match is not None else source_name


def _fetch_official_content(
    url: str,
    *,
    allowed_hosts: frozenset[str],
    allowed_media_types: frozenset[str],
    maximum_bytes: int = 5_000_000,
) -> tuple[bytes, str]:
    """Retrieve bounded content from an allow-listed official HTTPS host."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in allowed_hosts:
        raise PortSourceError("Provider refused a non-official source URL.")
    request = Request(  # noqa: S310 - caller fixes and allow-lists the authority URL
        url,
        headers={
            "User-Agent": "TideForge/0.1 authoritative-reference-refresh",
            "Accept": ",".join(sorted(allowed_media_types)),
            "Connection": "close",
        },
    )
    tls_context = ssl.create_default_context(cafile=certifi.where())
    last_error: OSError | None = None
    for _attempt in range(3):
        try:
            with urlopen(request, timeout=30, context=tls_context) as response:  # noqa: S310
                response_url = urlparse(response.geturl())
                if response_url.scheme != "https" or response_url.hostname not in allowed_hosts:
                    raise PortSourceError(
                        "Official source redirected outside its allow-listed HTTPS host."
                    )
                content_type = str(response.headers.get_content_type())
                payload = bytes(response.read(maximum_bytes + 1))
                charset_value = response.headers.get_content_charset()
                charset = charset_value if isinstance(charset_value, str) else "utf-8"
            break
        except OSError as exc:
            last_error = exc
    else:
        raise PortSourceError(
            f"Failed to retrieve official source {url} after 3 attempts: {last_error}"
        ) from last_error
    if len(payload) > maximum_bytes:
        raise PortSourceError(
            f"Official source exceeded the {maximum_bytes}-byte safety limit: {url}"
        )
    if content_type not in allowed_media_types:
        raise PortSourceError(f"Official source returned unexpected media type {content_type}.")
    return payload, charset


def fetch_official_bytes(
    url: str,
    *,
    allowed_hosts: frozenset[str],
    allowed_media_types: frozenset[str],
    maximum_bytes: int = 5_000_000,
) -> bytes:
    """Retrieve bounded binary content from an allow-listed official HTTPS host."""
    payload, _charset = _fetch_official_content(
        url,
        allowed_hosts=allowed_hosts,
        allowed_media_types=allowed_media_types,
        maximum_bytes=maximum_bytes,
    )
    return payload


def fetch_official_text(
    url: str,
    *,
    allowed_hosts: frozenset[str],
    allowed_media_types: frozenset[str],
    maximum_bytes: int = 5_000_000,
) -> str:
    """Retrieve bounded text from an allow-listed official HTTPS host."""
    payload, charset = _fetch_official_content(
        url,
        allowed_hosts=allowed_hosts,
        allowed_media_types=allowed_media_types,
        maximum_bytes=maximum_bytes,
    )
    try:
        return payload.decode(charset)
    except (LookupError, UnicodeDecodeError) as exc:
        raise PortSourceError("Official source encoding could not be decoded.") from exc


def _draft_mentioned_in_remark(remark: str) -> float | None:
    patterns = (
        r"draft\s*up\s*to\s*(\d+(?:\.\d+)?)\s*M?",
        r"up\s*to\s*(\d+(?:\.\d+)?)\s*M?\.?\s*draft",
    )
    for pattern in patterns:
        match = re.search(pattern, remark, re.IGNORECASE)
        if match is not None:
            return float(match.group(1))
    return None


def _conditions(remark: str | None, tabulated_draft: float | None) -> tuple[BerthCondition, ...]:
    if not remark:
        return ()
    if re.search(r"high\s+tide", remark, re.IGNORECASE):
        mentioned_draft = _draft_mentioned_in_remark(remark)
        if re.search(r"berthing", remark, re.IGNORECASE):
            code = BerthConditionCode.HIGH_TIDE_BERTHING
        elif re.search(r"sai(?:l|ll)ing", remark, re.IGNORECASE):
            code = BerthConditionCode.HIGH_TIDE_SAILING
        else:
            code = BerthConditionCode.HIGH_TIDE_DRAFT_ALLOWANCE

        activation_above: float | None = None
        activation_at_or_above: float | None = None
        if mentioned_draft is None:
            return (
                BerthCondition(
                    code=code,
                    source_text=remark,
                    always_requires_confirmation=True,
                ),
            )
        if tabulated_draft is not None and mentioned_draft > tabulated_draft:
            activation_above = tabulated_draft
            code = BerthConditionCode.HIGH_TIDE_DRAFT_ALLOWANCE
        else:
            activation_at_or_above = mentioned_draft
        return (
            BerthCondition(
                code=code,
                source_text=remark,
                activation_above_draft_metres=activation_above,
                activation_at_or_above_draft_metres=activation_at_or_above,
                conditional_max_draft_metres=mentioned_draft,
            ),
        )

    return (
        BerthCondition(
            code=BerthConditionCode.OPERATIONAL_RESTRICTION,
            source_text=remark,
            always_requires_confirmation=True,
        ),
    )


class ParadipPortAuthorityProvider:
    """Acquire and normalize PPA berth data without a runtime live dependency."""

    provider_name = "ParadipPortAuthorityProvider"
    provider_version = "1.0.0"
    parser_version = "1.0.0"
    critical_berth_ids = frozenset({"PPA-BERTH-03"})

    def _fetch(self, url: str) -> str:
        return fetch_official_text(
            url,
            allowed_hosts=frozenset({"paradipport.gov.in", "www.paradipport.gov.in"}),
            allowed_media_types=frozenset({"text/html", "application/xhtml+xml"}),
        )

    def acquire(self, *, retrieved_at: datetime | None = None) -> PortReferenceSnapshot:
        """Fetch both official pages and return a validated candidate snapshot."""
        acquisition_time = retrieved_at or datetime.now(UTC)
        berth_html = self._fetch(PPA_BERTH_SOURCE_URL)
        policy_html = self._fetch(PPA_POLICY_SOURCE_URL)
        return self.parse(
            berth_html,
            policy_html=policy_html,
            retrieved_at=acquisition_time,
        )

    def parse(
        self,
        berth_html: str,
        *,
        policy_html: str | None,
        retrieved_at: datetime,
    ) -> PortReferenceSnapshot:
        """Parse official HTML into normalized, validated domain contracts."""
        source_updated_date = _parse_page_updated_date(berth_html)
        rows = self._find_berth_rows(berth_html)
        berths = tuple(self._normalize_row(row) for row in rows)
        semantic_payload = json.dumps(
            [berth.model_dump(mode="json", exclude={"provenance"}) for berth in berths],
            sort_keys=True,
            separators=(",", ":"),
        )
        semantic_hash = hashlib.sha256(semantic_payload.encode("utf-8")).hexdigest()
        source_provenance = Provenance(
            source_name="Berth Specifications",
            source_url=PPA_BERTH_SOURCE_URL,
            publisher=PPA_PUBLISHER,
            retrieved_at=retrieved_at,
            effective_date=None,
            license_class=None,
            quality_class=ProvenanceQuality.AUTHORITATIVE,
            is_synthetic=False,
            notes=(
                "Official page update date is stored separately from effective_date; "
                "the page does not state that its update date is an operational effective date."
            ),
        )
        source = ReferenceSource(
            source_title="Berth Specifications",
            source_url=PPA_BERTH_SOURCE_URL,
            source_updated_date=source_updated_date,
            retrieved_at=retrieved_at,
            content_sha256=semantic_hash,
            content_scope="normalized semantic berth-table content",
            provenance=source_provenance,
        )
        related_sources = (
            (self._policy_reference(policy_html, retrieved_at)) if policy_html is not None else None
        )
        date_component = source_updated_date.isoformat() if source_updated_date else "undated"
        snapshot = PortReferenceSnapshot(
            reference_id=f"ppa-paradip-berths-{date_component}-{semantic_hash[:12]}",
            provider=self.provider_name,
            provider_version=self.provider_version,
            parser_version=self.parser_version,
            created_at=retrieved_at,
            record_count=len(berths),
            source=source,
            related_sources=(related_sources,) if related_sources is not None else (),
            berths=tuple(
                berth.model_copy(update={"provenance": source_provenance}) for berth in berths
            ),
        )
        self.validate_candidate(snapshot)
        return snapshot

    def _find_berth_rows(self, source_html: str) -> list[list[str]]:
        extractor = TableExtractor()
        extractor.feed(source_html)
        for table in extractor.tables:
            rows = expanded_rows(table)
            header_index = self._header_index(rows)
            if header_index is None:
                continue
            data_rows = [row for row in rows[header_index + 1 :] if row and row[0].isdigit()]
            if not data_rows:
                raise SourceDriftError("The berth table was found but contained zero data rows.")
            if any(len(row) < 8 for row in data_rows):
                raise SourceDriftError(
                    "A berth row no longer contains all required semantic columns."
                )
            return data_rows
        raise SourceDriftError("Required berth table or semantic columns disappeared.")

    @staticmethod
    def _header_index(rows: list[list[str]]) -> int | None:
        for index, row in enumerate(rows):
            normalized = [re.sub(r"[^a-z]+", " ", cell.casefold()).strip() for cell in row]
            requirements = {
                "new berth name",
                "commodity",
                "loa",
                "beam",
                "draft",
                "remarks",
            }
            if requirements.issubset(set(normalized)) and any(
                "mechanical" in cell or "mechinical" in cell for cell in normalized
            ):
                return index
        return None

    @staticmethod
    def _normalize_row(row: list[str]) -> BerthReference:
        try:
            sequence = int(row[0])
        except ValueError as exc:
            raise SourceDriftError(f"Invalid source sequence: {row[0]!r}") from exc
        source_name = row[1]
        commodity = row[2]
        if not source_name or not commodity:
            raise SourceDriftError(f"Record {sequence} lost its berth name or commodity.")
        draft = _parse_positive_number(row[5], "draft", sequence)
        remarks = row[6] or None
        handling = row[7] or None
        unknown_provenance = Provenance()
        return BerthReference(
            berth_id=f"PPA-BERTH-{sequence:02d}",
            source_sequence=sequence,
            source_berth_name=source_name,
            canonical_name=_canonical_name(source_name),
            source_commodity=commodity,
            normalized_commodities=normalize_commodity(commodity),
            max_loa_metres=_parse_positive_number(row[3], "LOA", sequence),
            max_beam_metres=_parse_positive_number(row[4], "beam", sequence),
            max_draft_metres=draft,
            source_handling=handling,
            handling_classification=normalize_handling(handling),
            source_remarks=remarks,
            conditions=_conditions(remarks, draft),
            provenance=unknown_provenance,
        )

    @staticmethod
    def _policy_reference(policy_html: str, retrieved_at: datetime) -> ReferenceSource:
        updated_date = _parse_page_updated_date(policy_html)
        rows = re.findall(r"<tr\b[^>]*>.*?</tr>", policy_html, flags=re.IGNORECASE | re.DOTALL)
        matching_row = next(
            (
                row
                for row in rows
                if "Revised Berthing Policy for the FY 2026-27"
                in clean_text(re.sub(r"<[^>]+>", " ", row))
            ),
            None,
        )
        if matching_row is None:
            raise SourceDriftError(
                "Current revised FY 2026-27 berthing-policy listing disappeared."
            )
        link_match = re.search(r'href=["\']([^"\']+)["\']', matching_row, re.IGNORECASE)
        if link_match is None:
            raise SourceDriftError("Current revised berthing-policy document link disappeared.")
        document_url = html.unescape(link_match.group(1))
        parsed_url = urlparse(document_url)
        if parsed_url.scheme != "https" or parsed_url.hostname not in {
            "paradipport.gov.in",
            "www.paradipport.gov.in",
        }:
            raise SourceDriftError(
                "Berthing-policy document no longer points to the official host."
            )
        policy_semantics = json.dumps(
            {
                "document_title": "Revised Berthing Policy for the FY 2026-27",
                "document_url": document_url,
                "source_updated_date": updated_date.isoformat() if updated_date else None,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        content_hash = hashlib.sha256(policy_semantics.encode("utf-8")).hexdigest()
        provenance = Provenance(
            source_name="Berthing Policy",
            source_url=PPA_POLICY_SOURCE_URL,
            publisher=PPA_PUBLISHER,
            retrieved_at=retrieved_at,
            effective_date=None,
            license_class=None,
            quality_class=ProvenanceQuality.AUTHORITATIVE,
            is_synthetic=False,
            notes=(
                "Policy is retained as related provenance only. Its rules are not merged "
                "into berth dimensions or feasibility checks in Phase B1."
            ),
        )
        return ReferenceSource(
            source_title="Berthing Policy",
            source_url=PPA_POLICY_SOURCE_URL,
            document_title="Revised Berthing Policy for the FY 2026-27",
            document_url=document_url,
            source_updated_date=updated_date,
            retrieved_at=retrieved_at,
            content_sha256=content_hash,
            content_scope="normalized semantic current-policy listing",
            provenance=provenance,
        )

    def validate_candidate(
        self,
        candidate: PortReferenceSnapshot,
        previous: PortReferenceSnapshot | None = None,
        *,
        allow_record_drift: bool = False,
    ) -> None:
        """Reject empty, partial, duplicate, regressive, or surprising refreshes."""
        identifiers = {berth.berth_id for berth in candidate.berths}
        missing_critical = self.critical_berth_ids - identifiers
        if missing_critical:
            raise SourceDriftError(
                f"Critical expected berth identifiers disappeared: {sorted(missing_critical)}"
            )
        if previous is None:
            return
        previous_ids = {berth.berth_id for berth in previous.berths}
        if not allow_record_drift and identifiers != previous_ids:
            raise SourceDriftError(
                "Berth identifier set changed; manual review is required before replacement."
            )
        old_date = previous.source.source_updated_date
        new_date = candidate.source.source_updated_date
        if old_date is not None and new_date is not None and new_date < old_date:
            raise SourceDriftError(
                "Candidate source update date is older than the installed snapshot."
            )

    def refresh(
        self,
        snapshot_path: Path = DEFAULT_SNAPSHOT_PATH,
        *,
        allow_record_drift: bool = False,
    ) -> PortReferenceSnapshot:
        """Atomically install a validated candidate, preserving the previous file on failure."""
        previous = load_snapshot(snapshot_path) if snapshot_path.exists() else None
        try:
            candidate = self.acquire()
            self.validate_candidate(
                candidate,
                previous,
                allow_record_drift=allow_record_drift,
            )
        except (PortSourceError, ValueError) as exc:
            raise SnapshotRefreshError(
                f"Refresh rejected; previous snapshot preserved: {exc}"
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
            load_snapshot(temporary_path)
            os.replace(temporary_path, snapshot_path)
        except (OSError, ValueError) as exc:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise SnapshotRefreshError(
                f"Refresh installation failed; previous snapshot preserved: {exc}"
            ) from exc
        return candidate


def load_snapshot(path: Path = DEFAULT_SNAPSHOT_PATH) -> PortReferenceSnapshot:
    """Load and validate the repository's last-known-valid snapshot."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return PortReferenceSnapshot.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise SnapshotRefreshError(f"Invalid Paradip reference snapshot at {path}: {exc}") from exc
