"""Versioned semantic JSON identity; independent of whitespace, newlines and archive metadata."""

import hashlib
import json
import math
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel


def semantic_content(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return semantic_content(value.model_dump(mode="python"))
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        # Pydantic defaults may start as 10 while a JSON round-trip yields 10.0.
        # Their semantic numeric value is identical; archive bytes need not be.
        return int(value)
    if isinstance(value, dict):
        return {str(k): semantic_content(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [semantic_content(v) for v in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        semantic_content(value),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
        ensure_ascii=True,
    ).encode("utf-8")


def fingerprint(value: object) -> str:
    return hashlib.sha256(
        canonical_bytes({"semantic_schema": "route-rate-1.0", "content": value})
    ).hexdigest()
