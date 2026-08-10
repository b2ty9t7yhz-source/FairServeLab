"""CSV workload trace validation and canonical serialization."""

from __future__ import annotations

import csv
import hashlib
import io
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from fairservelab.contracts import Request

TRACE_FIELDS = (
    "request_id",
    "tenant_id",
    "arrival_time",
    "service_time",
    "priority",
    "weight",
    "deadline",
)


class TraceValidationError(ValueError):
    """Raised when a workload trace violates the V1 schema."""


@dataclass(frozen=True, slots=True)
class TraceData:
    """A validated, sorted trace and its canonical SHA-256."""

    requests: tuple[Request, ...]
    sha256: str
    source: str


def load_trace(path: str | Path) -> TraceData:
    """Load and validate a canonical V1 CSV trace."""

    trace_path = Path(path)
    try:
        raw = trace_path.read_bytes()
    except OSError as error:
        raise TraceValidationError(
            f"Cannot read trace {trace_path}: {error}"
        ) from error

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise TraceValidationError("Trace must be UTF-8 encoded") from error

    reader = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(reader.fieldnames or ()) != TRACE_FIELDS:
        raise TraceValidationError(
            "Trace header must exactly match: " + ",".join(TRACE_FIELDS)
        )

    requests: list[Request] = []
    for row_number, row in enumerate(reader, start=2):
        if None in row:
            raise TraceValidationError(f"Row {row_number} has extra columns")
        try:
            requests.append(_request_from_row(row))
        except (TypeError, ValueError) as error:
            raise TraceValidationError(f"Row {row_number}: {error}") from error

    validated = validate_requests(requests)
    return TraceData(
        requests=validated,
        sha256=hashlib.sha256(raw).hexdigest(),
        source=str(trace_path.resolve()),
    )


def validate_requests(requests: Iterable[Request]) -> tuple[Request, ...]:
    """Validate trace-level invariants and return deterministic order."""

    materialized = tuple(requests)
    if not materialized:
        raise TraceValidationError("Trace must contain at least one request")

    seen_ids: set[str] = set()
    tenant_weights: dict[str, int] = {}
    for request in materialized:
        if not isinstance(request, Request):
            raise TypeError("Every trace item must be a Request")
        if request.request_id in seen_ids:
            raise TraceValidationError(f"Duplicate request_id: {request.request_id}")
        seen_ids.add(request.request_id)
        previous_weight = tenant_weights.setdefault(request.tenant_id, request.weight)
        if previous_weight != request.weight:
            raise TraceValidationError(
                f"Tenant {request.tenant_id} has inconsistent weights"
            )

    return tuple(
        sorted(materialized, key=lambda item: (item.arrival_time, item.request_id))
    )


def canonical_trace_bytes(requests: Iterable[Request]) -> bytes:
    """Serialize validated requests to deterministic UTF-8 CSV bytes."""

    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=TRACE_FIELDS, lineterminator="\n")
    writer.writeheader()
    for request in validate_requests(requests):
        writer.writerow(
            {
                "request_id": request.request_id,
                "tenant_id": request.tenant_id,
                "arrival_time": request.arrival_time,
                "service_time": request.service_time,
                "priority": request.priority,
                "weight": request.weight,
                "deadline": "" if request.deadline is None else request.deadline,
            }
        )
    return output.getvalue().encode("utf-8")


def trace_sha256(requests: Iterable[Request]) -> str:
    """Return the canonical SHA-256 for in-memory requests."""

    return hashlib.sha256(canonical_trace_bytes(requests)).hexdigest()


def write_trace(path: str | Path, requests: Iterable[Request]) -> str:
    """Write a canonical trace and return its SHA-256."""

    trace_path = Path(path)
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_trace_bytes(requests)
    trace_path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def _request_from_row(row: dict[str | None, str | None]) -> Request:
    values = {key: (row[key] or "").strip() for key in TRACE_FIELDS}
    for required in TRACE_FIELDS[:-1]:
        if not values[required]:
            raise ValueError(f"{required} must not be empty")

    return Request(
        request_id=values["request_id"],
        tenant_id=values["tenant_id"],
        arrival_time=_parse_integer("arrival_time", values["arrival_time"]),
        service_time=_parse_integer("service_time", values["service_time"]),
        priority=_parse_integer("priority", values["priority"]),
        weight=_parse_integer("weight", values["weight"]),
        deadline=(
            None
            if not values["deadline"]
            else _parse_integer("deadline", values["deadline"])
        ),
    )


def _parse_integer(name: str, value: str) -> int:
    try:
        return int(value)
    except ValueError as error:
        raise ValueError(f"{name} must be an integer") from error
