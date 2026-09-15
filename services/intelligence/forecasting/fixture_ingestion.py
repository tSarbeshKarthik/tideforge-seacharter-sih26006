"""Deterministic, fail-closed fixture validation; no model training or rate conversion."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from pydantic import AwareDatetime, TypeAdapter, ValidationError

from domain.enums import ContractStructure, ProvenanceQuality
from domain.external_planning import ExecutionMode, PlanningReason
from domain.freight_fixtures import (
    RATE_BASIS,
    CommercialRateBasis,
    ComparabilityResult,
    FixtureIngestionResult,
    FixtureRejection,
    FixtureSource,
    HistoricalFreightFixture,
    IneligibleFixture,
)
from forecasting.location_scope import route_is_resolved

R = PlanningReason


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _normalize(row: Mapping[str, object]) -> dict[str, Any]:
    # Match the domain's string normalization before resolving fixture identities.
    result = {key: value.strip() if isinstance(value, str) else value for key, value in row.items()}
    for field in ("cost_scope", "allowed_uses", "quality_flags"):
        value = result.get(field)
        if isinstance(value, str):
            try:
                result[field] = json.loads(value)
            except json.JSONDecodeError:
                pass  # Model validation reports the original invalid cell.
    if result.get("is_synthetic") in ("true", "false"):
        result["is_synthetic"] = result["is_synthetic"] == "true"
    revision = result.get("revision_id")
    if isinstance(revision, str) and revision.isascii() and revision.isdecimal():
        result["revision_id"] = int(revision)
    return result


def commercial_reasons(basis: CommercialRateBasis) -> tuple[PlanningReason, ...]:
    reasons: list[PlanningReason] = []
    if basis.rate_basis_id != RATE_BASIS or basis.contract_type not in (
        ContractStructure.SPOT,
        ContractStructure.COA,
    ):
        reasons.append(R.UNSUPPORTED_RATE_BASIS)
    if (
        basis.rate_status != "CONCLUDED_FIXTURE"
        or basis.gross_or_net == "UNKNOWN"
        or basis.commission_status == "UNKNOWN"
        or not basis.cost_scope.is_resolved()
    ):
        reasons.append(R.AMBIGUOUS_COMMERCIAL_TERMS)
    return tuple(reasons)


def compare_rate_basis(
    left: CommercialRateBasis,
    right: CommercialRateBasis,
) -> ComparabilityResult:
    reasons = {*commercial_reasons(left), *commercial_reasons(right)}
    if left.comparison_key() != right.comparison_key():
        reasons.add(R.INCOMPATIBLE_COMMERCIAL_BASIS)
    return ComparabilityResult(comparable=not reasons, reasons=tuple(sorted(reasons)))


def fixture_eligibility(
    fixture: HistoricalFreightFixture,
    *,
    as_of: datetime,
    mode: ExecutionMode,
) -> tuple[PlanningReason, ...]:
    as_of = TypeAdapter(AwareDatetime).validate_python(as_of)
    reasons = set(commercial_reasons(fixture))
    if fixture.label_available_at > as_of:
        reasons.add(R.UNAVAILABLE_AT_AS_OF)
    if fixture.rights_valid_from > as_of:
        reasons.add(R.RIGHTS_UNAVAILABLE)
    if fixture.rights_valid_to <= as_of:
        reasons.add(R.RIGHTS_EXPIRED)
    if "TRAINING" not in fixture.allowed_uses:
        reasons.add(R.TRAINING_USE_PROHIBITED)
    if mode == ExecutionMode.RESEARCH_ANALYSIS and "RESEARCH" not in fixture.allowed_uses:
        reasons.add(R.TRAINING_USE_PROHIBITED)
    if mode == ExecutionMode.OPERATIONAL_DECISION_SUPPORT and (
        "OPERATIONAL_INFERENCE" not in fixture.allowed_uses
    ):
        reasons.add(R.OPERATIONAL_USE_PROHIBITED)
    if fixture.is_synthetic:
        # Demo/research may retain synthetic records, never real-market training eligibility.
        reasons.add(R.SYNTHETIC_TARGET)
    if fixture.provenance_quality == ProvenanceQuality.UNKNOWN:
        reasons.add(R.PROVENANCE_UNRESOLVED)
    if fixture.quality_flags:
        reasons.add(R.INVALID_RECORD)
    if not route_is_resolved(fixture.origin_location_id, fixture.destination_location_id):
        reasons.add(R.ROUTE_IDENTITY_UNRESOLVED)
    return tuple(sorted(reasons))


def _validation_reasons(
    error: ValidationError, row: Mapping[str, object]
) -> tuple[PlanningReason, ...]:
    reasons: set[PlanningReason] = set()
    for item in error.errors():
        field = item["loc"][0] if item["loc"] else ""
        if field == "freight_rate_usd_per_mt":
            reasons.add(R.MISSING_TARGET if row.get(str(field)) in (None, "") else R.INVALID_RATE)
        elif field == "cargo_quantity_mt":
            reasons.add(R.INVALID_QUANTITY)
        elif field == "target_measure":
            reasons.add(R.NON_FIXTURE_TARGET)
        elif field == "target_unit":
            reasons.add(R.UNSUPPORTED_UNIT)
        elif field == "vessel_class":
            reasons.add(R.UNSUPPORTED_VESSEL_CLASS)
        elif field == "commodity":
            reasons.add(R.UNSUPPORTED_COMMODITY)
        elif field in (
            "rights_id",
            "allowed_uses",
            "rights_valid_from",
            "rights_valid_to",
            "redistribution_policy",
        ):
            reasons.add(R.RIGHTS_UNAVAILABLE)
        elif field in (
            "fixture_date",
            "label_available_at",
            "ingested_at",
            "laycan_start",
            "laycan_end",
            "timestamp_precision",
        ):
            reasons.add(R.INVALID_DATE)
        elif field in ("cost_scope", "gross_or_net", "commission_status", "rate_status"):
            reasons.add(R.AMBIGUOUS_COMMERCIAL_TERMS)
        elif field in ("rate_basis_id", "contract_type"):
            reasons.add(R.UNSUPPORTED_RATE_BASIS)
        else:
            reasons.add(R.INVALID_RECORD)
        for code in (R.REVERSED_LAYCAN, R.INVALID_DATE, R.ROUTE_IDENTITY_UNRESOLVED):
            if code.value in item["msg"]:
                reasons.discard(R.INVALID_RECORD)
                reasons.add(code)
    return tuple(sorted(reasons))


def ingest_fixtures(
    rows: Sequence[Mapping[str, object]],
    *,
    source: FixtureSource,
    as_of: datetime,
    mode: ExecutionMode,
) -> FixtureIngestionResult:
    """Retain every rejected record; select the latest revision available at as_of.

    Source is an administrator-supplied evidence manifest, not an HTTP user assertion.
    raw_sha256 links the original evidence document; source_checksum fingerprints
    this normalized transport batch, avoiding self-referential checksums.
    """
    as_of = TypeAdapter(AwareDatetime).validate_python(as_of)
    ordered = sorted((_normalize(row) for row in rows), key=_json)
    checksum = hashlib.sha256(_json(ordered).encode()).hexdigest()
    rejected: list[FixtureRejection] = []
    accepted: list[HistoricalFreightFixture] = []
    latest: dict[str, int] = {}
    ambiguous: set[str] = set()
    identities: list[tuple[str, int] | None] = []
    for row in ordered:
        identity, revision = row.get("fixture_id"), row.get("revision_id")
        if isinstance(identity, str) and type(revision) is int:
            identities.append((identity, revision))
            try:
                available = TypeAdapter(AwareDatetime).validate_python(
                    row.get("label_available_at")
                )
                if available <= as_of:
                    latest[identity] = max(latest.get(identity, -1), revision)
            except ValidationError:
                ambiguous.add(identity)
        else:
            identities.append(None)
            if isinstance(identity, str):
                ambiguous.add(identity)
    counts = Counter(key for key in identities if key is not None)
    representations: dict[tuple[str, int], set[str]] = {}
    for key, row in zip(identities, ordered, strict=True):
        if key is not None:
            representations.setdefault(key, set()).add(_json(row))
    seen: set[tuple[str, int]] = set()
    for key, row in zip(identities, ordered, strict=True):
        raw = _json(row)
        reasons: tuple[PlanningReason, ...] = ()
        errors: tuple[str, ...] = ()
        if key is not None and counts[key] > 1 and len(representations[key]) > 1:
            reasons = (R.CONFLICTING_REVISION,)
        elif key is not None and key in seen:
            reasons = (R.DUPLICATE_FIXTURE,)
        else:
            try:
                fixture = HistoricalFreightFixture.model_validate(row)
                if (fixture.source_id, fixture.source_version, fixture.raw_sha256) != (
                    source.source_id,
                    source.source_version,
                    source.raw_sha256,
                ):
                    reasons = (R.SOURCE_LINEAGE_MISMATCH,)
                else:
                    accepted.append(fixture)
            except ValidationError as exc:
                reasons = _validation_reasons(exc, row)
                errors = tuple(".".join(str(part) for part in e["loc"]) for e in exc.errors())
        if key is not None:
            seen.add(key)
        if reasons:
            rejected.append(
                FixtureRejection(
                    record_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                    raw_record_json=raw,
                    reasons=reasons,
                    field_errors=errors,
                )
            )
    accepted.sort(key=lambda f: (f.fixture_id, f.revision_id))
    eligible: list[HistoricalFreightFixture] = []
    ineligible: list[IneligibleFixture] = []
    for fixture in accepted:
        reasons_set = set(fixture_eligibility(fixture, as_of=as_of, mode=mode))
        if fixture.fixture_id in ambiguous:
            reasons_set.add(R.CONFLICTING_REVISION)
        if fixture.revision_id < latest.get(fixture.fixture_id, fixture.revision_id):
            reasons_set.add(R.SUPERSEDED_REVISION)
        if reasons_set:
            ineligible.append(
                IneligibleFixture(fixture=fixture, reasons=tuple(sorted(reasons_set)))
            )
        else:
            eligible.append(fixture)
    return FixtureIngestionResult(
        mode=mode,
        source=source,
        source_checksum=checksum,
        checksum_basis="CANONICAL_NORMALIZED_ROWS",
        as_of=as_of,
        accepted_raw_fixtures=tuple(accepted),
        rejected_fixtures=tuple(rejected),
        training_eligible_fixtures=tuple(eligible),
        training_ineligible_fixtures=tuple(ineligible),
        submitted_count=len(rows),
        accepted_count=len(accepted),
        rejected_count=len(rejected),
        eligible_count=len(eligible),
        ineligible_count=len(ineligible),
    )


def ingest_fixture_csv(
    payload: bytes,
    *,
    source: FixtureSource,
    as_of: datetime,
    mode: ExecutionMode,
) -> FixtureIngestionResult:
    """CSV dates/numbers are validated normally; compound cells contain JSON.

    Invalid CSV framing/encoding is a batch error, never a silently dropped row.
    """
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), strict=True)
    if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("INVALID_RECORD: CSV requires unique column names.")
    rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("INVALID_RECORD: CSV row width differs from header.")
    result = ingest_fixtures(rows, source=source, as_of=as_of, mode=mode)
    return result.model_copy(
        update={
            "source_checksum": hashlib.sha256(payload).hexdigest(),
            "checksum_basis": "CSV_BYTES",
        }
    )
