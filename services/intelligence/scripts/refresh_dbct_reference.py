"""Explicit live refresh command for the DBCT/Hay Point reference snapshot."""

from __future__ import annotations

import argparse

from ports import (
    DEFAULT_DBCT_SNAPSHOT_PATH,
    DbctTerminalDataProvider,
    SnapshotRefreshError,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch, validate, and atomically install official DBCT reference data."
    )
    parser.parse_args()
    try:
        snapshot = DbctTerminalDataProvider().refresh()
    except SnapshotRefreshError as exc:
        parser.exit(status=1, message=f"DBCT refresh failed: {exc}\n")
    print(
        f"Installed {snapshot.record_count} authoritative DBCT berth records at "
        f"{DEFAULT_DBCT_SNAPSHOT_PATH} ({snapshot.reference_id})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
