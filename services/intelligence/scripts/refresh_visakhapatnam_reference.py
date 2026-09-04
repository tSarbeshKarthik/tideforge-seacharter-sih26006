"""Explicit live refresh command for the VPA berth reference snapshot."""

from __future__ import annotations

import argparse

from ports import (
    DEFAULT_VISAKHAPATNAM_SNAPSHOT_PATH,
    SnapshotRefreshError,
    VisakhapatnamPortAuthorityProvider,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch, validate, and atomically install official VPA berth data."
    )
    parser.parse_args()
    try:
        snapshot = VisakhapatnamPortAuthorityProvider().refresh()
    except SnapshotRefreshError as exc:
        parser.exit(status=1, message=f"Visakhapatnam refresh failed: {exc}\n")
    print(
        f"Installed {snapshot.record_count} authoritative VPA berth records at "
        f"{DEFAULT_VISAKHAPATNAM_SNAPSHOT_PATH} ({snapshot.reference_id})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
