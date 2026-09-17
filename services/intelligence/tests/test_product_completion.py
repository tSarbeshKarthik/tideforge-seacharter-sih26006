"""Product boundaries and durable receipts. Fixtures are explicitly synthetic."""

import asyncio
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Scope

from decision.api_boundary import MAX_BODY, PlanningBoundary
from decision.ledger import DecisionLedger, LedgerUnavailableError
from decision.planning import plan_procurement
from decision.planning_api import api_planning_catalog
from domain.planning_inputs import ProcurementPlanRequest
from main import app
from tests.planning_samples import catalog, request, request_dict


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("TIDEFORGE_LEDGER_PATH", str(tmp_path / "private" / "ledger.sqlite3"))
    monkeypatch.delenv("TIDEFORGE_API_KEY", raising=False)
    app.dependency_overrides[api_planning_catalog] = catalog
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_ledger_roundtrip_deterministic_receipts_and_no_raw_inputs(tmp_path: Path) -> None:
    result = plan_procurement(request(), catalog())
    ledger = DecisionLedger(tmp_path / "receipts.sqlite3")
    a, b = ledger.append(result), ledger.append(result)
    assert a["ledger_id"] != b["ledger_id"]
    assert a["output_fingerprint"] == b["output_fingerprint"]
    assert a["request_fingerprint"] == result.input_fingerprint
    assert ledger.read(a["ledger_id"])[0] == a
    assert ledger.read(result.plan_id)[0] == b
    assert "test://" not in json.dumps(a)
    assert "vessels" not in a and "reference_rates" not in a
    assert a["recommendation"]["risk"] == result.recommendation.risk.model_dump(mode="json")


def test_ledger_is_append_only_atomic_and_bounded(tmp_path: Path) -> None:
    path = tmp_path / "receipts.sqlite3"
    ledger = DecisionLedger(path)
    result = plan_procurement(request(), catalog())
    ledger.append(result)
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda _: ledger.append(result), range(8)))
    assert len(ledger.read(limit=50)) == 9
    assert len({r["ledger_id"] for r in receipts}) == 8
    with sqlite3.connect(path) as conn:
        for command in ("DELETE FROM decisions", "UPDATE decisions SET plan_id='tampered'"):
            with pytest.raises(sqlite3.IntegrityError, match="Append-only"):
                conn.execute(command)
    with pytest.raises(ValueError, match="LIMIT_EXCEEDED"):
        ledger.read(limit=51)


def test_ledger_integrity_detects_modified_receipt(tmp_path: Path) -> None:
    path = tmp_path / "receipts.sqlite3"
    ledger = DecisionLedger(path)
    ledger.append(plan_procurement(request(), catalog()))
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TRIGGER no_update")
        conn.execute("UPDATE decisions SET receipt='{}'")
    with pytest.raises(LedgerUnavailableError):
        ledger.read()


def test_commit_and_lookup_api(client: TestClient) -> None:
    response = client.post("/v1/planning/commit", json=request_dict())
    assert response.status_code == 200
    payload = response.json()
    receipt = payload["record"]
    assert receipt["durable"] is True
    assert client.get(f"/v1/planning/records/{receipt['ledger_id']}").json() == receipt
    assert client.get(f"/v1/planning/records/{receipt['plan_id']}").json() == receipt
    assert client.get("/v1/planning/records?limit=1").json() == [receipt]
    assert client.get("/v1/planning/records?limit=51").status_code == 422
    assert client.get("/v1/planning/records/missing").status_code == 404


def test_operational_commit_failure_never_claims_durability(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "not-a-directory"
    path.write_text("sentinel")
    monkeypatch.setenv("TIDEFORGE_LEDGER_PATH", str(path / "private.sqlite3"))
    data = request_dict()
    data["procurement"]["mode"] = "OPERATIONAL_DECISION_SUPPORT"
    response = client.post("/v1/planning/commit", json=data)
    assert response.status_code == 503
    assert response.json()["detail"]["durable"] is False
    assert str(tmp_path) not in response.text
    assert client.post("/v1/planning/procurement-plan", json=data).status_code == 200
    assert client.get("/v1/planning/records").status_code == 503


def test_auth_boundary_and_health(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TIDEFORGE_API_KEY", "synthetic-test-secret")
    assert client.post("/v1/planning/procurement-plan", json=request_dict()).status_code == 401
    assert client.get("/v1/planning/records").status_code == 401
    assert client.get("/health").status_code == 200
    assert (
        client.get(
            "/v1/product/sources", headers={"x-tideforge-key": "synthetic-test-secret"}
        ).status_code
        == 200
    )


def test_payload_size_and_safe_validation(client: TestClient) -> None:
    response = client.post("/v1/planning/procurement-plan", content=b"x" * (MAX_BODY + 1))
    assert response.status_code == 413
    data = request_dict()
    data["secret_path"] = "/private/do-not-echo/token"
    response = client.post("/v1/planning/procurement-plan", json=data)
    assert response.status_code == 422
    assert "do-not-echo" not in response.text
    assert "input" not in response.json()["detail"][0]


@pytest.mark.parametrize(
    "field,count",
    [
        ("vessels", 21),
        ("offers", 11),
        ("review_dates", 11),
        ("loading_dates", 31),
        ("spot_fixation_fractions", 12),
    ],
)
def test_controlled_collections_are_bounded(field: str, count: int) -> None:
    data = request_dict()
    data[field] = [data.get(field, [0])[0]] * count if data.get(field) else [{}] * count
    with pytest.raises(ValueError):
        ProcurementPlanRequest.model_validate(data)


@pytest.mark.parametrize("count", [19, 20001])
def test_scenario_count_bounds(count: int) -> None:
    data = request_dict()
    data["scenarios"]["count"] = count
    with pytest.raises(ValueError):
        ProcurementPlanRequest.model_validate(data)


def test_source_geography_and_partial_adapter_failure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIDEFORGE_ROUTE_RATE_DATASET", "/missing/private/source.json")
    payload = client.get("/v1/product/sources").json()
    assert len(payload["sources"]) == 9
    assert payload["sources"][0]["status"] == "UNAVAILABLE"
    ids = {x["location_id"] for x in payload["locations"]}
    assert {"COUNTRY-AU", "COUNTRY-US", "COUNTRY-MZ", "COUNTRY-RU", "COUNTRY-ID"} <= ids
    assert {
        "PORT-PARADIP",
        "PORT-VISAKHAPATNAM",
        "PORT-GANGAVARAM",
        "PORT-GOPALPUR",
        "PORT-DHAMRA",
        "PORT-HALDIA",
        "AREA-SAGAR",
        "AREA-SANDHEADS",
    } <= ids
    assert "/missing/private" not in json.dumps(payload)
    assert "reference_paths" not in json.dumps(payload)


def test_readiness_no_real_model(client: TestClient) -> None:
    from tests.external_planning_samples import procurement_request

    data = procurement_request().model_dump(mode="json")
    response = client.post("/v1/product/readiness", json=data)
    assert response.status_code == 200
    assert response.json()["readiness"]["route_rate_model"]["ready"] is False
    assert all(f["point_estimate_usd_per_mt"] is None for f in response.json()["forecasts"])


async def test_concurrent_resource_boundary() -> None:
    entered = asyncio.Event()
    release = asyncio.Event()

    async def downstream(scope: Any, receive: Any, send: Any) -> None:
        entered.set()
        await release.wait()

    boundary = PlanningBoundary(downstream)
    scope: Scope = {"type": "http", "path": "/v1/planning/procurement-plan", "headers": []}
    messages: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": b"{}"}

    async def send(message: Message) -> None:
        messages.append(message)

    tasks = [asyncio.create_task(boundary(scope, receive, send)) for _ in range(2)]
    await entered.wait()
    await asyncio.sleep(0)
    await boundary(scope, receive, send)
    assert messages[0]["status"] == 429
    release.set()
    await asyncio.gather(*tasks)
    assert boundary.active == 0
