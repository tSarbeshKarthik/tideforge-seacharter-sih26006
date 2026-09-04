"""Explicit live refresh command for the Paradip reference snapshot."""

from __future__ import annotations

import argparse

from ports import DEFAULT_SNAPSHOT_PATH, ParadipPortAuthorityProvider, SnapshotRefreshError


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch, validate, and atomically install official PPA berth reference data."
    )
    parser.add_argument(
        "--allow-record-drift",
        action="store_true",
        help="Allow a reviewed berth identifier-set change while retaining all other guards.",
    )
    args = parser.parse_args()
    provider = ParadipPortAuthorityProvider()
    try:
        snapshot = provider.refresh(allow_record_drift=args.allow_record_drift)
    except SnapshotRefreshError as exc:
        parser.exit(status=1, message=f"Paradip refresh failed: {exc}\n")
    print(
        f"Installed {snapshot.record_count} authoritative records at "
        f"{DEFAULT_SNAPSHOT_PATH} ({snapshot.reference_id})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
