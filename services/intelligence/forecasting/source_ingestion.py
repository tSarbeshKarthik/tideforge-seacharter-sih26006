"""Strict source-specific importers for external freight-model features."""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Literal

from openpyxl import load_workbook  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.enums import ProvenanceQuality


class SourceSchemaError(ValueError):
    """A supplied source no longer matches its explicitly supported schema."""


class SourceFrequency(StrEnum):
    DAILY = "DAILY"
    MONTHLY = "MONTHLY"


class ExternalSourceUseStatus(StrEnum):
    APPROVED_SUPPORTING_FEATURE = "APPROVED_SUPPORTING_FEATURE"
    BLOCKED = "BLOCKED"


class TargetCompatibilityStatus(StrEnum):
    COMPATIBLE = "COMPATIBLE"
    NO_TEMPORAL_OVERLAP = "NO_TEMPORAL_OVERLAP"


class ExternalSeriesObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    series_id: str = Field(min_length=1)
    period: date
    observed_at: datetime
    available_at: datetime
    value: float | None
    unit: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_timing(self) -> ExternalSeriesObservation:
        if self.observed_at.tzinfo is None or self.available_at.tzinfo is None:
            raise ValueError("Source timestamps must be timezone-aware.")
        if self.available_at < self.observed_at:
            raise ValueError("A source value cannot be available before it is observed.")
        return self


class SourceImportMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_title: str = Field(min_length=1)
    source_identity: str = Field(min_length=1)
    source_reference: str | None = None
    update_date: date | None = None
    frequency: SourceFrequency
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    row_count: int = Field(ge=0)
    period_start: date | None = None
    period_end: date | None = None
    series_units: dict[str, str]
    provenance_quality: ProvenanceQuality
    licence_basis: str | None = None
    limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_coverage(self) -> SourceImportMetadata:
        if (self.period_start is None) != (self.period_end is None):
            raise ValueError("Source coverage dates must be both known or both unknown.")
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("Source coverage end cannot precede its start.")
        return self


class ExternalSourceDataset(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    metadata: SourceImportMetadata
    observations: tuple[ExternalSeriesObservation, ...]


class ExternalSourceRegistryEntry(BaseModel):
    """Metadata-only registration for an audited supporting-feature source."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9._-]{2,127}$")
    use_status: ExternalSourceUseStatus
    target_compatibility: TargetCompatibilityStatus
    missing_observation_counts: dict[str, int]
    metadata: SourceImportMetadata
    notes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_registration(self) -> ExternalSourceRegistryEntry:
        if set(self.missing_observation_counts) != set(self.metadata.series_units):
            raise ValueError("Missingness counts must cover every registered source series.")
        if any(
            count < 0 or count > self.metadata.row_count
            for count in self.missing_observation_counts.values()
        ):
            raise ValueError("Source missingness counts must be within the imported row count.")
        if (
            self.use_status == ExternalSourceUseStatus.APPROVED_SUPPORTING_FEATURE
            and self.metadata.provenance_quality == ProvenanceQuality.UNKNOWN
        ):
            raise ValueError("An UNKNOWN-provenance source cannot be approved as a feature.")
        if (
            self.target_compatibility == TargetCompatibilityStatus.NO_TEMPORAL_OVERLAP
            and self.use_status != ExternalSourceUseStatus.BLOCKED
        ):
            raise ValueError("A non-overlapping source must remain blocked for this target.")
        return self


class ExternalSourceRegistry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    entries: tuple[ExternalSourceRegistryEntry, ...] = ()

    @model_validator(mode="after")
    def validate_unique_sources(self) -> ExternalSourceRegistry:
        source_ids = [entry.source_id for entry in self.entries]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("External source registry identifiers must be unique.")
        return self


PINK_SHEET_TITLE = "World Bank Commodity Price Data (The Pink Sheet)"
PINK_SHEET_SHEET = "Monthly Prices"
PINK_SHEET_SOURCE = "World Bank Commodity Price Data (The Pink Sheet)"
PINK_SHEET_SOURCE_REFERENCE = "https://www.worldbank.org/en/research/commodity-markets"
PINK_SHEET_LABELS = {
    "WB_BRENT": "Crude oil, Brent",
    "WB_WTI": "Crude oil, WTI",
    "WB_COAL_AUSTRALIAN": "Coal, Australian",
    "WB_COAL_SOUTH_AFRICAN": "Coal, South African",
}
PINK_SHEET_EXPECTED_COLUMNS = {
    "WB_BRENT": 2,
    "WB_WTI": 4,
    "WB_COAL_AUSTRALIAN": 5,
    "WB_COAL_SOUTH_AFRICAN": 6,
}
PINK_SHEET_MISSING_MARKERS = {"", "-", "..", "…", "—", "�"}


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _next_month_start(period: date) -> date:
    if period.month == 12:
        return date(period.year + 1, 1, 1)
    return date(period.year, period.month + 1, 1)


def _parse_month(value: object) -> date | None:
    if isinstance(value, datetime):
        return date(value.year, value.month, 1)
    if isinstance(value, date):
        return date(value.year, value.month, 1)
    if not isinstance(value, str):
        return None
    text = value.strip()
    for pattern in (r"^(\d{4})M(\d{1,2})$", r"^(\d{4})-(\d{1,2})$"):
        match = re.match(pattern, text, flags=re.IGNORECASE)
        if match:
            return date(int(match.group(1)), int(match.group(2)), 1)
    return None


def _parse_update_date(values: list[object]) -> date | None:
    for value in values:
        if isinstance(value, (datetime, date)):
            continue
        if not isinstance(value, str) or "updated" not in value.lower():
            continue
        cleaned = re.sub(r"^.*?updated(?:\s+on)?\s*:?\s*", "", value, flags=re.IGNORECASE)
        for pattern in ("%B %d, %Y", "%B %d %Y", "%d %B %Y"):
            try:
                return datetime.strptime(cleaned.strip(), pattern).date()
            except ValueError:
                continue
    return None


def _pink_sheet_label(value: object) -> str:
    """Normalize only the Pink Sheet's documented trailing footnote asterisks."""
    return re.sub(r"\s*\*+\s*$", "", str(value).strip())


def import_pink_sheet(path: Path) -> ExternalSourceDataset:
    """Parse the supported Pink Sheet workbook by validated semantic labels."""
    payload = path.read_bytes()
    try:
        workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl exposes several format-specific exceptions
        raise SourceSchemaError(f"Pink Sheet workbook cannot be opened: {exc}") from exc
    if PINK_SHEET_SHEET not in workbook.sheetnames:
        raise SourceSchemaError(f"Required sheet {PINK_SHEET_SHEET!r} is missing.")
    sheet = workbook[PINK_SHEET_SHEET]
    rows = [tuple(row) for row in sheet.iter_rows(values_only=True)]
    workbook.close()
    if not rows:
        raise SourceSchemaError("Pink Sheet worksheet is empty.")

    leading_values = [cell for row in rows[:15] for cell in row]
    title = next(
        (str(value).strip() for value in leading_values if value == PINK_SHEET_TITLE), None
    )
    if title is None:
        raise SourceSchemaError("Pink Sheet dataset title was not found exactly.")
    update_date = _parse_update_date(leading_values)
    if update_date is None:
        raise SourceSchemaError("Pink Sheet update date was not found.")

    label_to_series = {label: series_id for series_id, label in PINK_SHEET_LABELS.items()}
    header_index: int | None = None
    detected_columns: dict[str, int] = {}
    for row_index, row in enumerate(rows[:20]):
        candidate = {
            label_to_series[_pink_sheet_label(value)]: column_index
            for column_index, value in enumerate(row)
            if _pink_sheet_label(value) in label_to_series
        }
        if set(candidate) == set(PINK_SHEET_LABELS):
            header_index = row_index
            detected_columns = candidate
            break
    if header_index is None:
        raise SourceSchemaError("Required Pink Sheet commodity labels were not found together.")
    if detected_columns != PINK_SHEET_EXPECTED_COLUMNS:
        raise SourceSchemaError(
            "Pink Sheet label-to-column mapping changed; importer refuses positional ambiguity."
        )
    period_heading = rows[header_index][0]
    if period_heading is not None and str(period_heading).strip().lower() not in {
        "date",
        "month",
        "period",
    }:
        raise SourceSchemaError("Pink Sheet period column label is not recognized at column 0.")

    unit_row: tuple[object, ...] | None = None
    data_start = header_index + 1
    for row_index in range(header_index + 1, min(header_index + 5, len(rows))):
        if _parse_month(rows[row_index][0]) is not None:
            data_start = row_index
            break
        if unit_row is None and any(
            rows[row_index][column] for column in detected_columns.values()
        ):
            unit_row = rows[row_index]
    if unit_row is None:
        raise SourceSchemaError("Pink Sheet original unit row was not found.")
    units = {
        series_id: str(unit_row[column]).strip()
        for series_id, column in detected_columns.items()
        if unit_row[column] is not None and str(unit_row[column]).strip()
    }
    if set(units) != set(PINK_SHEET_LABELS):
        raise SourceSchemaError("Pink Sheet units are missing for one or more required series.")

    observations: list[ExternalSeriesObservation] = []
    periods: list[date] = []
    for row in rows[data_start:]:
        period = _parse_month(row[0])
        if period is None:
            if any(value is not None for value in row):
                raise SourceSchemaError("Unexpected non-month row within Pink Sheet data region.")
            continue
        periods.append(period)
        available = datetime.combine(_next_month_start(period), datetime.min.time(), tzinfo=UTC)
        observed = datetime.combine(period, datetime.min.time(), tzinfo=UTC)
        for series_id, column in detected_columns.items():
            raw_value = row[column]
            if raw_value is None or (
                isinstance(raw_value, str) and raw_value.strip() in PINK_SHEET_MISSING_MARKERS
            ):
                value = None
            elif isinstance(raw_value, (int, float)) and math.isfinite(float(raw_value)):
                value = float(raw_value)
            else:
                raise SourceSchemaError(
                    f"Non-numeric Pink Sheet value for {series_id} in {period.isoformat()}."
                )
            observations.append(
                ExternalSeriesObservation(
                    series_id=series_id,
                    period=period,
                    observed_at=observed,
                    available_at=available,
                    value=value,
                    unit=units[series_id],
                )
            )
    if not periods:
        raise SourceSchemaError("Pink Sheet contains no monthly observations.")
    return ExternalSourceDataset(
        metadata=SourceImportMetadata(
            dataset_title=title,
            source_identity=PINK_SHEET_SOURCE,
            source_reference=PINK_SHEET_SOURCE_REFERENCE,
            update_date=update_date,
            frequency=SourceFrequency.MONTHLY,
            content_sha256=_sha256(payload),
            row_count=len(set(periods)),
            period_start=min(periods),
            period_end=max(periods),
            series_units=units,
            provenance_quality=ProvenanceQuality.PUBLIC_THIRD_PARTY,
            licence_basis=(
                "Creative Commons Attribution 4.0 under the World Bank Dataset "
                "Terms of Use."
            ),
            limitations=(
                "Monthly values become model-available only from the next month.",
                "Australian coal is an external market feature, not coking-coal target data.",
            ),
        ),
        observations=tuple(observations),
    )


def import_wti_csv(path: Path) -> ExternalSourceDataset:
    """Parse DCOILWTICO without silently filling missing/non-trading-day values."""
    payload = path.read_bytes()
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SourceSchemaError("WTI CSV must be UTF-8 text.") from exc
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != ["observation_date", "DCOILWTICO"]:
        raise SourceSchemaError(
            "WTI CSV requires exactly observation_date,DCOILWTICO in that order."
        )
    observations: list[ExternalSeriesObservation] = []
    seen: set[date] = set()
    for row_number, row in enumerate(reader, start=2):
        try:
            period = date.fromisoformat(row["observation_date"].strip())
        except (AttributeError, ValueError) as exc:
            raise SourceSchemaError(f"Invalid WTI date at CSV row {row_number}.") from exc
        if period in seen:
            raise SourceSchemaError(f"Duplicate WTI date: {period.isoformat()}.")
        seen.add(period)
        raw_value = row["DCOILWTICO"].strip()
        if raw_value in {"", "."}:
            value = None
        else:
            try:
                value = float(raw_value)
            except ValueError as exc:
                raise SourceSchemaError(f"Invalid WTI value at CSV row {row_number}.") from exc
            if not math.isfinite(value):
                raise SourceSchemaError(f"Non-finite WTI value at CSV row {row_number}.")
        timestamp = datetime.combine(period, datetime.min.time(), tzinfo=UTC)
        available = timestamp + timedelta(days=1)
        observations.append(
            ExternalSeriesObservation(
                series_id="WTI_DCOILWTICO",
                period=period,
                observed_at=timestamp,
                available_at=available,
                value=value,
                unit="USD per barrel",
            )
        )
    if not observations:
        raise SourceSchemaError("WTI CSV contains no observations.")
    ordered = sorted(observations, key=lambda item: item.period)
    return ExternalSourceDataset(
        metadata=SourceImportMetadata(
            dataset_title="DCOILWTICO daily WTI observations",
            source_identity="DCOILWTICO source identity unresolved from CSV alone",
            frequency=SourceFrequency.DAILY,
            content_sha256=_sha256(payload),
            row_count=len(ordered),
            period_start=ordered[0].period,
            period_end=ordered[-1].period,
            series_units={"WTI_DCOILWTICO": "USD per barrel"},
            provenance_quality=ProvenanceQuality.UNKNOWN,
            licence_basis=None,
            limitations=(
                "Missing values remain unknown; no forward-fill is performed.",
                "Without a publication timestamp, a daily value is available next day.",
                "Publisher and use rights require an accompanying provenance manifest.",
            ),
        ),
        observations=tuple(ordered),
    )


def require_temporal_overlap(target_dates: tuple[date, ...], source: ExternalSourceDataset) -> None:
    """Reject an external feature source whose coverage cannot overlap the target."""
    if (
        not target_dates
        or source.metadata.period_start is None
        or source.metadata.period_end is None
    ):
        raise ValueError("Temporal overlap requires non-empty target and source coverage.")
    if (
        max(target_dates) < source.metadata.period_start
        or min(target_dates) > source.metadata.period_end
    ):
        raise ValueError("External feature has no temporal overlap with the freight target.")
