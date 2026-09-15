"""Synthetic contract tests; fixtures model assertions, never real-world observations."""

import csv
import hashlib
import io
import json
from copy import deepcopy
from typing import Any

import pytest
from pydantic import ValidationError

from domain.external_planning import ExecutionMode
from domain.external_planning import PlanningReason as R
from domain.freight_fixtures import CommercialRateBasis, HistoricalFreightFixture
from forecasting.fixture_ingestion import compare_rate_basis, ingest_fixture_csv, ingest_fixtures
from tests.external_planning_samples import AS_OF, MODE, SOURCE, basis, fixture_row


def ingest(*rows: dict[str, Any], mode: ExecutionMode = MODE) -> Any:
    return ingest_fixtures(rows, source=SOURCE, as_of=AS_OF, mode=mode)


def test_valid_source_assertion_eligible_and_lineage_retained() -> None:
    result = ingest(fixture_row())
    assert (result.submitted_count, result.accepted_count, result.eligible_count) == (1, 1, 1)
    assert result.source == SOURCE
    assert result.mode == MODE and result.as_of == AS_OF
    assert result.training_eligible_fixtures[0].freight_rate_usd_per_mt == 20
    assert result.rejected_count == result.ineligible_count == 0


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"freight_rate_usd_per_mt": None}, R.MISSING_TARGET),
        ({"freight_rate_usd_per_mt": ""}, R.MISSING_TARGET),
        ({"freight_rate_usd_per_mt": -1}, R.INVALID_RATE),
        ({"freight_rate_usd_per_mt": 0}, R.INVALID_RATE),
        ({"freight_rate_usd_per_mt": float("nan")}, R.INVALID_RATE),
        ({"freight_rate_usd_per_mt": float("inf")}, R.INVALID_RATE),
        ({"freight_rate_usd_per_mt": True}, R.INVALID_RATE),
        ({"cargo_quantity_mt": 0}, R.INVALID_QUANTITY),
        ({"cargo_quantity_mt": -5}, R.INVALID_QUANTITY),
        ({"cargo_quantity_mt": float("inf")}, R.INVALID_QUANTITY),
        ({"cargo_quantity_mt": True}, R.INVALID_QUANTITY),
        ({"laycan_start": "2026-05-16"}, R.REVERSED_LAYCAN),
        ({"fixture_date": "not-a-date"}, R.INVALID_DATE),
        ({"label_available_at": None}, R.INVALID_DATE),
        ({"label_available_at": "2026-05-02T00:00:00"}, R.INVALID_DATE),
        ({"ingested_at": "2026-01-01T00:00:00Z"}, R.INVALID_DATE),
        ({"target_measure": "PI"}, R.NON_FIXTURE_TARGET),
        ({"target_measure": "VOYAGE_ECONOMIC_COST"}, R.NON_FIXTURE_TARGET),
        ({"target_unit": "INDEX_POINTS"}, R.UNSUPPORTED_UNIT),
        ({"target_unit": "USD_PER_DAY"}, R.UNSUPPORTED_UNIT),
        ({"target_unit": "INR_PER_MT"}, R.UNSUPPORTED_UNIT),
        ({"vessel_class": "ULTRAMAX"}, R.UNSUPPORTED_VESSEL_CLASS),
        ({"commodity": "UNSPECIFIED"}, R.UNSUPPORTED_COMMODITY),
        ({"rights_id": None}, R.RIGHTS_UNAVAILABLE),
        ({"source_id": "another-source"}, R.SOURCE_LINEAGE_MISMATCH),
        ({"raw_sha256": "b" * 64}, R.SOURCE_LINEAGE_MISMATCH),
        ({"revision_id": 0.5}, R.INVALID_RECORD),
        ({"extra_guessed_field": 1}, R.INVALID_RECORD),
    ],
)
def test_invalid_records_explained(changes: dict[str, Any], reason: R) -> None:
    result = ingest(fixture_row(**changes))
    assert result.rejected_count == 1 and result.eligible_count == 0
    assert reason in result.rejected_fixtures[0].reasons
    raw = result.rejected_fixtures[0].raw_record_json
    assert result.rejected_fixtures[0].record_sha256 == hashlib.sha256(raw.encode()).hexdigest()


def test_absent_target_never_imputed() -> None:
    row = fixture_row()
    del row["freight_rate_usd_per_mt"]
    assert R.MISSING_TARGET in ingest(row).rejected_fixtures[0].reasons


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        (
            {"label_available_at": "2026-06-02T00:00:00Z", "ingested_at": "2026-06-03T00:00:00Z"},
            R.UNAVAILABLE_AT_AS_OF,
        ),
        ({"rights_valid_to": "2026-06-01T00:00:00Z"}, R.RIGHTS_EXPIRED),
        ({"rights_valid_from": "2026-06-02T00:00:00Z"}, R.RIGHTS_UNAVAILABLE),
        ({"allowed_uses": ["RESEARCH"]}, R.TRAINING_USE_PROHIBITED),
        ({"is_synthetic": True, "provenance_quality": "SYNTHETIC"}, R.SYNTHETIC_TARGET),
        ({"provenance_quality": "UNKNOWN"}, R.PROVENANCE_UNRESOLVED),
        ({"rate_basis_id": "PI_INDEX"}, R.UNSUPPORTED_RATE_BASIS),
        ({"rate_basis_id": "VOYAGE_ECONOMIC_COST"}, R.UNSUPPORTED_RATE_BASIS),
        ({"contract_type": "TIME_CHARTER"}, R.UNSUPPORTED_RATE_BASIS),
        ({"rate_status": "INDICATIVE_QUOTE"}, R.AMBIGUOUS_COMMERCIAL_TERMS),
        ({"gross_or_net": "UNKNOWN"}, R.AMBIGUOUS_COMMERCIAL_TERMS),
        ({"commission_status": "UNKNOWN"}, R.AMBIGUOUS_COMMERCIAL_TERMS),
        ({"origin_location_id": "COUNTRY-US"}, R.ROUTE_IDENTITY_UNRESOLVED),
        ({"destination_location_id": "AREA-SANDHEADS"}, R.ROUTE_IDENTITY_UNRESOLVED),
        ({"quality_flags": ["UNRESOLVED_DISPUTE"]}, R.INVALID_RECORD),
    ],
)
def test_valid_but_ineligible_records_retained(changes: dict[str, Any], reason: R) -> None:
    result = ingest(fixture_row(**changes))
    assert result.accepted_count == result.ineligible_count == 1
    assert result.eligible_count == 0
    assert reason in result.training_ineligible_fixtures[0].reasons


@pytest.mark.parametrize("mode", list(ExecutionMode))
def test_synthetic_targets_never_real_market_training(mode: ExecutionMode) -> None:
    result = ingest(fixture_row(is_synthetic=True, provenance_quality="SYNTHETIC"), mode=mode)
    assert result.eligible_count == 0
    assert R.SYNTHETIC_TARGET in result.training_ineligible_fixtures[0].reasons


def test_operational_rights_separate_from_research_rights() -> None:
    assert ingest(fixture_row()).eligible_count == 1
    report = ingest(fixture_row(), mode=ExecutionMode.OPERATIONAL_DECISION_SUPPORT)
    assert R.OPERATIONAL_USE_PROHIBITED in report.training_ineligible_fixtures[0].reasons
    row = fixture_row(allowed_uses=["TRAINING", "OPERATIONAL_INFERENCE"])
    assert ingest(row, mode=ExecutionMode.OPERATIONAL_DECISION_SUPPORT).eligible_count == 1
    assert ingest(row).eligible_count == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"gross_or_net": "NET"},
        {"commission_status": "EXCLUDED"},
        {"contract_type": "COA"},
        {"rate_status": "INDICATIVE_QUOTE"},
        {"rate_basis_id": "TIME_CHARTER_USD_PER_DAY"},
    ],
)
def test_commercial_basis_cannot_be_silently_pooled(changes: dict[str, Any]) -> None:
    left = CommercialRateBasis.model_validate(basis())
    right = CommercialRateBasis.model_validate({**basis(), **changes})
    result = compare_rate_basis(left, right)
    assert not result.comparable and R.INCOMPATIBLE_COMMERCIAL_BASIS in result.reasons


def test_scope_inclusions_and_perspective_control_comparability() -> None:
    left = CommercialRateBasis.model_validate(basis())
    changed = basis()
    changed["cost_scope"]["allocations"][1]["treatment"] = "INCLUDED_IN_FREIGHT"
    assert not compare_rate_basis(left, CommercialRateBasis.model_validate(changed)).comparable
    changed = basis()
    changed["cost_scope"]["perspective"] = "OWNER_OPERATOR"
    assert not compare_rate_basis(left, CommercialRateBasis.model_validate(changed)).comparable
    changed = basis()
    changed["cost_scope"]["allocations"].reverse()
    assert compare_rate_basis(left, CommercialRateBasis.model_validate(changed)).comparable
    changed["cost_scope"]["allocations"][0]["evidence_reference"] = None
    assert not compare_rate_basis(left, CommercialRateBasis.model_validate(changed)).comparable


def test_duplicate_revision_is_retained_once_and_rejection_explained() -> None:
    report = ingest(fixture_row(), fixture_row())
    assert report.eligible_count == report.rejected_count == 1
    assert report.rejected_fixtures[0].reasons == (R.DUPLICATE_FIXTURE,)


def test_whitespace_cannot_bypass_source_scoped_revision_identity() -> None:
    report = ingest(fixture_row(), fixture_row(fixture_id=" SYNTHETIC-UNIT-TEST-FIXTURE "))
    assert report.eligible_count == report.rejected_count == 1
    assert report.rejected_fixtures[0].reasons == (R.DUPLICATE_FIXTURE,)


def test_conflicting_revision_rejects_both_and_never_resurrects_old() -> None:
    report = ingest(
        fixture_row(),
        fixture_row(revision_id=1),
        fixture_row(revision_id=1, freight_rate_usd_per_mt=30),
    )
    assert report.eligible_count == 0 and report.rejected_count == 2
    assert all(R.CONFLICTING_REVISION in r.reasons for r in report.rejected_fixtures)
    assert R.SUPERSEDED_REVISION in report.training_ineligible_fixtures[0].reasons


@pytest.mark.parametrize(
    "newer",
    [
        {"rights_valid_to": "2026-06-01T00:00:00Z"},
        {"freight_rate_usd_per_mt": None},
        {"allowed_uses": []},
    ],
)
def test_unusable_newer_revision_does_not_resurrect_older(newer: dict[str, Any]) -> None:
    report = ingest(fixture_row(), fixture_row(revision_id=1, **newer))
    assert report.eligible_count == 0
    assert R.SUPERSEDED_REVISION in report.training_ineligible_fixtures[0].reasons


def test_future_revision_does_not_hide_as_of_observation() -> None:
    report = ingest(
        fixture_row(),
        fixture_row(
            revision_id=1,
            label_available_at="2026-06-02T00:00:00Z",
            ingested_at="2026-06-03T00:00:00Z",
        ),
    )
    assert report.eligible_count == 1 and report.training_eligible_fixtures[0].revision_id == 0


def test_latest_available_revision_and_deterministic_order() -> None:
    rows = [
        fixture_row(),
        fixture_row(revision_id=1),
        fixture_row(fixture_id="TEST-B"),
        fixture_row(fixture_id="TEST-C", freight_rate_usd_per_mt=None),
    ]
    before = deepcopy(rows)
    left, right = ingest(*rows), ingest(*reversed(rows))
    assert left.model_dump_json() == right.model_dump_json()
    assert rows == before and left.eligible_count == 2
    assert left.training_eligible_fixtures[0].revision_id == 1


def test_csv_and_normalized_records_agree_with_byte_checksum() -> None:
    row = fixture_row()
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(row))
    writer.writeheader()
    writer.writerow(
        {k: json.dumps(v) if isinstance(v, (dict, list, bool)) else v for k, v in row.items()}
    )
    payload = stream.getvalue().encode()
    report = ingest_fixture_csv(payload, source=SOURCE, as_of=AS_OF, mode=MODE)
    assert report.training_eligible_fixtures == ingest(row).training_eligible_fixtures
    assert report.checksum_basis == "CSV_BYTES"
    assert report.source_checksum == hashlib.sha256(payload).hexdigest()


@pytest.mark.parametrize("payload", [b"", b"a,a\n1,2\n", b"a,b\n1\n", b"a\n1,2\n"])
def test_malformed_csv_fails_explicitly(payload: bytes) -> None:
    with pytest.raises(ValueError, match="INVALID_RECORD"):
        ingest_fixture_csv(payload, source=SOURCE, as_of=AS_OF, mode=MODE)


def test_domain_itself_rejects_boolean_and_synthetic_misclassification() -> None:
    with pytest.raises(ValidationError):
        HistoricalFreightFixture.model_validate(fixture_row(freight_rate_usd_per_mt=True))
    with pytest.raises(ValidationError):
        HistoricalFreightFixture.model_validate(fixture_row(is_synthetic=True))
