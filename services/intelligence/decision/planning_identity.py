"""Independent external planner semantic identity, including existing vessel UUIDs."""

import hashlib
from typing import Any
from uuid import UUID

from forecasting.route_rate.identity import canonical_bytes, semantic_content


def _identifiers(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, dict):
        return {k: _identifiers(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_identifiers(v) for v in value]
    return value


def planning_hash(value: object) -> str:
    content = _identifiers(semantic_content(value))
    return hashlib.sha256(
        canonical_bytes({"schema": "external-planning-2.0", "value": content})
    ).hexdigest()
