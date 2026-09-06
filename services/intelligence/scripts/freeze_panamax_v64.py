"""Freeze from approved old data; fresh inspection reads headers and dates only."""

from __future__ import annotations

import csv
import hashlib
import json
import pickle
import platform
import shutil
import subprocess
from datetime import date, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

from openpyxl import load_workbook  # type: ignore[import-untyped]
from threadpoolctl import threadpool_limits  # type: ignore[import-untyped]

from forecasting.panamax_v64 import freeze_from_approved_csv

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = ROOT / "data/reference/freight"
FILES = (
    "Baltic_Dry_Indices_2012_2025_FIXED.csv",
    "Baltic Historical Data (1).xlsx",
    "Baltic Panamax Historical Data (1).csv",
)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def parse_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%b %d, %Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError("Unrecognized date encoding; quarantine requires manual date-only review.")


def quarantine_metadata(directory: Path) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    for name in FILES:
        path = directory / name
        tables: list[dict[str, Any]] = []
        if path.suffix == ".csv":
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                columns = list(reader.fieldnames or ())
                dates = [parse_date(row["Date"]) for row in reader if row["Date"]]
            tables.append(
                {
                    "table": name,
                    "columns": columns,
                    "date_count": len(dates),
                    "encoded_start": min(dates).isoformat(),
                    "encoded_end": max(dates).isoformat(),
                }
            )
        else:
            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                for sheet in workbook:
                    columns = list(next(sheet.iter_rows(min_row=1, max_row=1, values_only=True)))
                    if columns[0] != "Date":
                        raise ValueError("Workbook Date header changed.")
                    dates = [
                        parse_date(row[0])
                        for row in sheet.iter_rows(
                            min_row=2, min_col=1, max_col=1, values_only=True
                        )
                        if row[0]
                    ]
                    tables.append(
                        {
                            "table": sheet.title,
                            "columns": columns,
                            "date_count": len(dates),
                            "encoded_start": min(dates).isoformat(),
                            "encoded_end": max(dates).isoformat(),
                        }
                    )
            finally:
                workbook.close()
        entries.append(
            {
                "filename": name,
                "exists": True,
                "size_bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "tables": tables,
                "status": "QUARANTINED_FRESH_EVIDENCE",
                "rights_status": "USAGE_RIGHTS_UNRESOLVED",
            }
        )
    return {
        "schema_version": "1.0",
        "status": "QUARANTINED_FRESH_EVIDENCE",
        "rights_status": "USAGE_RIGHTS_UNRESOLVED",
        "files": entries,
        "inspection_scope": "File hashes, sizes, headers and dates only; no market values analyzed",
        "fresh_evidence_consumed": False,
        "evaluation_gate_activated": False,
        "date_warning": (
            "Workbook mixes text and Excel date cells. Encoded extrema are not validated "
            "chronology; reconcile against source before any future scoring."
        ),
        "supplier_origin": "User identifies files as Investing.com-derived; rights unresolved",
        "raw_redistribution_permitted": False,
    }


def main() -> None:
    if (REFERENCE / "panamax_pi_h10_v64_frozen.json").exists():
        raise FileExistsError("Candidate already frozen; do not refit or overwrite it.")
    quarantine = quarantine_metadata(ROOT / "data/incoming/fresh_validation")
    write_json(REFERENCE / "panamax_fresh_quarantine.json", quarantine)
    with threadpool_limits(limits=1):
        metadata, bundle = freeze_from_approved_csv(
            (ROOT / "data/incoming/friends/BDI_data (1).csv").read_bytes()
        )
    metadata["numerical_thread_limit"] = 1
    artifact = REFERENCE / "models/panamax_pi_h10_v64_frozen.pkl"
    artifact.write_bytes(pickle.dumps(bundle, protocol=5))
    metadata["model_artifact"] = {
        "path": artifact.relative_to(ROOT).as_posix(),
        "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "origin": "Locally trained from approved old data; no supplied pickle loaded",
    }
    metadata["dependencies"] = {
        name: version(name)
        for name in ("numpy", "scipy", "scikit-learn", "joblib", "threadpoolctl", "openpyxl")
    }
    metadata["dependencies"]["python"] = platform.python_version()
    metadata["code_provenance"] = {
        "base_commit": subprocess.check_output(  # noqa: S603 -- fixed read-only git arguments
            [shutil.which("git") or "git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "source_hash_encoding": "UTF-8 bytes with CRLF normalized to LF",
        "source_sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in (
                "services/intelligence/forecasting/panamax_v64.py",
                "services/intelligence/forecasting/seacharter_candidate.py",
                "services/intelligence/scripts/freeze_panamax_v64.py",
            )
        },
        "freeze_commit_resolution": (
            "git log -1 --format=%H -- data/reference/freight/panamax_pi_h10_v64_frozen.json"
        ),
    }
    metadata["evaluation_gate"] = {
        "activated": False,
        "consumed": False,
        "receipt_path": "data/incoming/fresh_validation/PANAMAX_PI_H10_V6_4_FROZEN.consumed.json",
        "reset_permitted": False,
    }
    write_json(REFERENCE / "panamax_pi_h10_v64_frozen.json", metadata)
    print(json.dumps(metadata["development"], indent=2))


if __name__ == "__main__":
    main()
