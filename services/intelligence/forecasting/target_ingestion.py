"""Strict approved-target import boundary for the expected dry-bulk index CSV."""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from domain.enums import VesselSizeClass
from domain.freight_forecasting import (
    FreightDatasetManifest,
    FreightMarketObservation,
    FreightMeasureType,
    FreightUnit,
)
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
    cti: float | None


@dataclass(frozen=True)
class ImportedFreightTarget:
    rows: tuple[DryBulkIndexRow, ...]
    pi_points: tuple[FreightSeriesPoint, ...]
    authorization: TargetAuthorizationAssessment

    def market_observations(
        self, manifest: FreightDatasetManifest
    ) -> tuple[FreightMarketObservation, ...]:
        """Represent PI rows for readiness without inventing fixture or route-rate fields."""
        return tuple(
            FreightMarketObservation(
                observed_at=datetime.combine(
                    row.observed_on, datetime.min.time(), tzinfo=UTC
                ),
                observation_date=row.observed_on,
                measure_type=FreightMeasureType.MARKET_INDEX,
                value=row.pi,
                unit=FreightUnit.INDEX_POINTS,
                route_id="MARKET-PANAMAX",
                vessel_class=VesselSizeClass.PANAMAX,
                provenance=manifest.provenance,
                is_synthetic=False,
                notes=(
                    "Date-granularity open-research Panamax index observation; "
                    "not a route freight rate."
                ),
            )
            for row in self.rows
        )


def _date(value: str, row_number: int) -> date:
    for pattern in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%b %d, %Y"):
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


def _optional_positive_number(value: str, column: str, row_number: int) -> float | None:
    if not value.strip():
        return None
    return _positive_number(value, column, row_number)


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
                cti=_optional_positive_number(row["CTI"], "CTI", row_number),
            )
        )
    if not rows:
        raise TargetSourceError("Freight target CSV contains no observations.")
    dates = tuple(row.observed_on for row in rows)
    if len(dates) != len(set(dates)):
        raise TargetSourceError("Freight target dates must be unique.")
    if dates not in (tuple(sorted(dates)), tuple(sorted(dates, reverse=True))):
        raise TargetSourceError(
            "Freight target dates must be chronological or reverse chronological."
        )
    rows.sort(key=lambda item: item.observed_on)
    dates = tuple(row.observed_on for row in rows)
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
