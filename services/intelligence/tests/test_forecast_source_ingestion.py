"""Offline tests for strict external-feature source ingestion."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook  # type: ignore[import-untyped]

from forecasting.source_ingestion import (
    PINK_SHEET_TITLE,
    SourceFrequency,
    SourceSchemaError,
    import_pink_sheet,
    import_wti_csv,
    require_temporal_overlap,
)


def _synthetic_pink_sheet(path: Path, *, shifted_bug: bool = False) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Monthly Prices"
    sheet.append([PINK_SHEET_TITLE])
    sheet.append(["Updated on September 02, 2026"])
    sheet.append([])
    if shifted_bug:
        sheet.append(
            [
                "Date",
                "Crude oil, average",
                "Crude oil, Dubai",
                "Crude oil, Brent",
                "Crude oil, WTI",
                "Coal, South African **",
                "Coal, Australian",
            ]
        )
    else:
        sheet.append(
            [
                "Date",
                "Crude oil, average",
                "Crude oil, Brent",
                "Crude oil, Dubai",
                "Crude oil, WTI",
                "Coal, Australian",
                "Coal, South African",
            ]
        )
    sheet.append(["", "$/bbl", "$/bbl", "$/bbl", "$/bbl", "$/mt", "$/mt"])
    sheet.append(["2026M01", 70.0, 71.0, 72.0, 73.0, 101.0, "�"])
    sheet.append(["2026M02", 74.0, 75.0, 76.0, 77.0, 102.0, 82.0])
    workbook.save(path)


def test_pink_sheet_uses_validated_brent_and_australian_coal_labels(tmp_path: Path) -> None:
    path = tmp_path / "synthetic-pink-sheet.xlsx"
    _synthetic_pink_sheet(path)
    dataset = import_pink_sheet(path)
    january = {item.series_id: item for item in dataset.observations if item.period.month == 1}
    assert january["WB_BRENT"].value == 71.0
    assert january["WB_WTI"].value == 73.0
    assert january["WB_COAL_AUSTRALIAN"].value == 101.0
    assert january["WB_COAL_SOUTH_AFRICAN"].value is None


def test_pink_sheet_metadata_checksum_units_and_coverage_are_preserved(tmp_path: Path) -> None:
    path = tmp_path / "synthetic-pink-sheet.xlsx"
    _synthetic_pink_sheet(path)
    dataset = import_pink_sheet(path)
    metadata = dataset.metadata
    assert metadata.dataset_title == PINK_SHEET_TITLE
    assert metadata.update_date == date(2026, 9, 2)
    assert metadata.frequency == SourceFrequency.MONTHLY
    assert metadata.series_units["WB_BRENT"] == "$/bbl"
    assert metadata.row_count == 2
    assert metadata.period_start == date(2026, 1, 1)
    assert metadata.period_end == date(2026, 2, 1)
    assert metadata.content_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_monthly_feature_is_available_only_from_following_month(tmp_path: Path) -> None:
    path = tmp_path / "synthetic-pink-sheet.xlsx"
    _synthetic_pink_sheet(path)
    january_brent = next(
        item
        for item in import_pink_sheet(path).observations
        if item.series_id == "WB_BRENT" and item.period == date(2026, 1, 1)
    )
    assert january_brent.available_at.date() == date(2026, 2, 1)
    assert january_brent.available_at.date() > date(2026, 1, 5)


def test_old_notebook_column_mapping_fails_loudly(tmp_path: Path) -> None:
    path = tmp_path / "synthetic-shifted-pink-sheet.xlsx"
    _synthetic_pink_sheet(path, shifted_bug=True)
    with pytest.raises(SourceSchemaError, match="mapping changed"):
        import_pink_sheet(path)


def test_pink_sheet_missing_title_or_sheet_is_rejected(tmp_path: Path) -> None:
    workbook = Workbook()
    workbook.active.title = "Wrong"
    path = tmp_path / "synthetic-wrong.xlsx"
    workbook.save(path)
    with pytest.raises(SourceSchemaError, match="Required sheet"):
        import_pink_sheet(path)


def test_wti_preserves_missing_values_without_forward_fill(tmp_path: Path) -> None:
    path = tmp_path / "synthetic-wti.csv"
    path.write_text(
        "observation_date,DCOILWTICO\n2026-08-28,75.5\n2026-08-29,.\n2026-09-01,76.25\n",
        encoding="utf-8",
    )
    dataset = import_wti_csv(path)
    assert tuple(item.value for item in dataset.observations) == (75.5, None, 76.25)
    assert dataset.observations[0].available_at.date() == date(2026, 8, 29)
    assert dataset.metadata.limitations[0].startswith("Missing values remain unknown")


def test_wti_requires_exact_schema_and_unique_dates(tmp_path: Path) -> None:
    wrong = tmp_path / "synthetic-wti-wrong.csv"
    wrong.write_text("date,value\n2026-09-01,1\n", encoding="utf-8")
    with pytest.raises(SourceSchemaError, match="requires exactly"):
        import_wti_csv(wrong)
    duplicate = tmp_path / "synthetic-wti-duplicate.csv"
    duplicate.write_text(
        "observation_date,DCOILWTICO\n2026-09-01,1\n2026-09-01,2\n",
        encoding="utf-8",
    )
    with pytest.raises(SourceSchemaError, match="Duplicate"):
        import_wti_csv(duplicate)


def test_wti_must_temporally_overlap_target(tmp_path: Path) -> None:
    path = tmp_path / "synthetic-wti.csv"
    path.write_text("observation_date,DCOILWTICO\n2026-09-01,76.25\n", encoding="utf-8")
    source = import_wti_csv(path)
    with pytest.raises(ValueError, match="no temporal overlap"):
        require_temporal_overlap((date(2019, 7, 1),), source)
    require_temporal_overlap((date(2026, 9, 1),), source)
