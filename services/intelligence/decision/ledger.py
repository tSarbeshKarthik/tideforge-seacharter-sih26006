"""Append-only SQLite receipts. No input payloads, raw fixtures or private paths are stored.

Replay means reading the recorded decision summary, not re-training or silently
recomputing against today's evidence. Independent recomputation needs original inputs.
"""

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from decision.planning_identity import planning_hash
from domain.planning_results import ProcurementPlanResult


class LedgerUnavailableError(RuntimeError):
    pass


def ledger_path() -> Path:
    return Path(os.environ.get("TIDEFORGE_LEDGER_PATH", ".local/decision-ledger.sqlite3"))


class DecisionLedger:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        conn = sqlite3.connect(self.path, timeout=3)
        self.path.chmod(0o600)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS decisions "
            "(id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, created_at TEXT NOT NULL, "
            "receipt TEXT NOT NULL)"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS plan_lookup ON decisions(plan_id)")
        conn.execute(
            "CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON decisions "
            "BEGIN SELECT RAISE(ABORT, 'Append-only ledger'); END"
        )
        conn.execute(
            "CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON decisions "
            "BEGIN SELECT RAISE(ABORT, 'Append-only ledger'); END"
        )
        return conn

    def append(
        self, result: ProcurementPlanResult, *, catalog_version: str | None = None
    ) -> dict[str, Any]:
        recommendation = result.recommendation
        forecasts = [f for c in result.candidates for f in c.forecasts]
        if recommendation:
            forecasts.extend(recommendation.forecasts)
        receipt: dict[str, Any] = {
            "ledger_id": str(uuid4()),
            "plan_id": result.plan_id,
            "request_id": result.request_id,
            "created_at": datetime.now(UTC).isoformat(),
            "mode": result.mode.value,
            "request_fingerprint": result.input_fingerprint,
            "output_fingerprint": planning_hash(result),
            "engine_version": result.methodology,
            "planning_catalog_version": catalog_version,
            "policy_version": result.policy.version,
            "scenario_version": result.scenarios.version,
            "scenario_configuration_fingerprint": planning_hash(result.scenarios.configuration),
            "scenario_configuration": None
            if result.scenarios.configuration is None
            else {
                "version": result.scenarios.configuration.version,
                "seed": result.scenarios.configuration.seed,
                "count": result.scenarios.configuration.count,
                "dependence_calibration": result.scenarios.configuration.dependence_calibration,
                "variables": [
                    v.model_dump(mode="json", exclude={"evidence"})
                    for v in result.scenarios.configuration.variables
                ],
                "evidence_fingerprint": planning_hash(result.scenarios.configuration),
            },
            "scenario_fingerprint": result.scenarios.fingerprint,
            "scenario_seed": result.scenarios.seed,
            "scenario_count": result.scenarios.scenario_count,
            "scenario_calibration": result.scenarios.calibration_status,
            "evidence_fingerprint": planning_hash(result.evidence_references),
            "models": [
                {
                    "model_id": f.model_id,
                    "model_version": f.model_version,
                    "dataset_id": f.dataset_id,
                    "feature_version": f.feature_set_version,
                    "evidence_fingerprint": planning_hash(f.evidence),
                    "dataset_fingerprint": f.evidence.dataset_fingerprint if f.evidence else None,
                    "artifact_semantic_hash": f.evidence.artifact_semantic_hash
                    if f.evidence
                    else None,
                    "evaluation_fingerprint": f.evidence.evaluation_fingerprint
                    if f.evidence
                    else None,
                    "training_cutoff": f.training_cutoff.isoformat() if f.training_cutoff else None,
                    "rights_status": f.rights_status,
                }
                for f in forecasts
            ],
            "readiness": result.status,
            "execution_ready": result.execution_ready,
            "booking_clearance": False,
            "recommendation": None
            if recommendation is None
            else {
                "alternative_id": recommendation.alternative_id,
                "action": recommendation.action,
                "contract_structure": recommendation.contract_structure,
                "price_fixation_fraction": recommendation.price_fixation_fraction,
                "capacity_coverage_fraction": recommendation.capacity_coverage_fraction,
                "risk": recommendation.risk.model_dump(mode="json"),
            },
            "replay_scope": "RECORDED_SUMMARY; original governed inputs required to recompute",
            "durable": True,
        }
        receipt["receipt_fingerprint"] = planning_hash(receipt)
        try:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        "INSERT INTO decisions VALUES (?, ?, ?, ?)",
                        (
                            receipt["ledger_id"],
                            result.plan_id,
                            receipt["created_at"],
                            json.dumps(receipt, sort_keys=True, allow_nan=False),
                        ),
                    )
            finally:
                conn.close()
        except (OSError, sqlite3.Error) as exc:
            raise LedgerUnavailableError("LEDGER_UNAVAILABLE") from exc
        return receipt

    def read(self, identifier: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        if not 1 <= limit <= 50:
            raise ValueError("LIMIT_EXCEEDED")
        try:
            conn = self._connect()
            try:
                if identifier is None:
                    rows = conn.execute(
                        "SELECT receipt FROM decisions ORDER BY created_at DESC, id DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT receipt FROM decisions WHERE id=? OR plan_id=? "
                        "ORDER BY created_at DESC, id DESC LIMIT ?",
                        (identifier, identifier, limit),
                    ).fetchall()
                receipts: list[dict[str, Any]] = [json.loads(row[0]) for row in rows]
                for receipt in receipts:
                    claimed = receipt.pop("receipt_fingerprint")
                    if planning_hash(receipt) != claimed:
                        raise LedgerUnavailableError("LEDGER_INTEGRITY_ERROR")
                    receipt["receipt_fingerprint"] = claimed
                return receipts
            finally:
                conn.close()
        except (OSError, sqlite3.Error, ValueError, KeyError) as exc:
            raise LedgerUnavailableError("LEDGER_UNAVAILABLE") from exc
