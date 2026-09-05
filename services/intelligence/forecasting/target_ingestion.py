"""Strict approved-target import boundary for the expected dry-bulk index CSV."""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from domain.freight_forecasting import FreightDatasetManifest
from domain.ml_forecasting import TargetDataRights, TargetUseStatus
from forecasting.features import FreightSeriesPoint
from forecasting.governance import (
    TargetAuthorizationAssessment,
    assess_target_authorization,
)

TARGET_COLUMNS = ("Date", "HSI", "SI", "PI", "CI", "DTI", "CTI")


class TargetSourceError(ValueError):
    """The target is unauthorized or does not match its declared schema."""


@dataclass(frozen=True)
class DryBulkIndexRow:
    observed_on: date
    hsi: float
    si: float
    pi: float
    ci: float
    dti: float
    cti: float


@dataclass(frozen=True)
class ImportedFreightTarget:
    rows: tuple[DryBulkIndexRow, ...]
    pi_points: tuple[FreightSeriesPoint, ...]
    authorization: TargetAuthorizationAssessment


def _date(value: str, row_number: int) -> date:
    for pattern in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value.strip(), pattern).date()
        except ValueError:
            continue
    raise TargetSourceError(f"Invalid target date at row {row_number}.")


def _positive_number(value: str, column: str, row_number: int) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise TargetSourceError(f"Invalid {column} value at row {row_number}.") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise TargetSourceError(f"{column} must be finite and positive at row {row_number}.")
    return parsed


def import_approved_pi_target(
    path: Path,
    *,
    manifest: FreightDatasetManifest,
    rights: TargetDataRights | None,
) -> ImportedFreightTarget:
    """Authorize exact bytes before parsing PI as MARKET_INDEX observations."""
    payload = path.read_bytes()
    authorization = assess_target_authorization(manifest, rights, payload)
    if authorization.status == TargetUseStatus.BLOCKED:
        raise TargetSourceError(
            "Freight target authorization blocked: " + ", ".join(authorization.reasons)
        )
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise TargetSourceError("Freight target CSV must be UTF-8 text.") from exc
    reader = csv.DictReader(io.StringIO(text))
    if tuple(reader.fieldnames or ()) != TARGET_COLUMNS:
        raise TargetSourceError(
            "Freight target CSV schema must exactly match Date,HSI,SI,PI,CI,DTI,CTI."
        )
    rows: list[DryBulkIndexRow] = []
    for row_number, row in enumerate(reader, start=2):
        rows.append(
            DryBulkIndexRow(
                observed_on=_date(row["Date"], row_number),
                hsi=_positive_number(row["HSI"], "HSI", row_number),
                si=_positive_number(row["SI"], "SI", row_number),
                pi=_positive_number(row["PI"], "PI", row_number),
                ci=_positive_number(row["CI"], "CI", row_number),
                dti=_positive_number(row["DTI"], "DTI", row_number),
                cti=_positive_number(row["CTI"], "CTI", row_number),
            )
        )
    if not rows:
        raise TargetSourceError("Freight target CSV contains no observations.")
    dates = tuple(row.observed_on for row in rows)
    if dates != tuple(sorted(dates)) or len(dates) != len(set(dates)):
        raise TargetSourceError("Freight target dates must be unique and chronological.")
    if manifest.observation_count != len(rows):
        raise TargetSourceError("Target manifest observation count does not match parsed rows.")
    if (
        manifest.observation_period_start != dates[0]
        or manifest.observation_period_end != dates[-1]
    ):
        raise TargetSourceError("Target manifest coverage does not match parsed dates.")
    return ImportedFreightTarget(
        rows=tuple(rows),
        pi_points=tuple(FreightSeriesPoint(row.observed_on, row.pi) for row in rows),
        authorization=authorization,
    )
