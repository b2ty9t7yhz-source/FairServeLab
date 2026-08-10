from pathlib import Path

import pytest

from fairservelab.contracts import Request
from fairservelab.generator import SyntheticTraceConfig, generate_trace
from fairservelab.traces import (
    TraceValidationError,
    load_trace,
    trace_sha256,
    validate_requests,
    write_trace,
)


def _request(request_id: str, *, tenant: str = "tenant-a", weight: int = 1) -> Request:
    return Request(request_id, tenant, 0, 5, 0, weight)


def test_trace_round_trip_is_canonical(tmp_path: Path) -> None:
    requests = (
        Request("r2", "tenant-b", 5, 3, 1, 2),
        Request("r1", "tenant-a", 0, 4, 0, 1, deadline=10),
    )
    path = tmp_path / "trace.csv"

    digest = write_trace(path, requests)
    loaded = load_trace(path)

    assert loaded.requests[0].request_id == "r1"
    assert loaded.requests[1].request_id == "r2"
    assert loaded.sha256 == digest == trace_sha256(requests)


def test_trace_rejects_duplicate_request_id() -> None:
    with pytest.raises(TraceValidationError, match="Duplicate request_id"):
        validate_requests((_request("r1"), _request("r1", tenant="tenant-b")))


def test_trace_rejects_inconsistent_tenant_weights() -> None:
    with pytest.raises(TraceValidationError, match="inconsistent weights"):
        validate_requests((_request("r1", weight=1), _request("r2", weight=2)))


def test_trace_rejects_wrong_header(tmp_path: Path) -> None:
    path = tmp_path / "trace.csv"
    path.write_text("request_id,tenant_id\nr1,t1\n", encoding="utf-8")

    with pytest.raises(TraceValidationError, match="header must exactly match"):
        load_trace(path)


def test_fixed_seed_generator_is_reproducible() -> None:
    config = SyntheticTraceConfig(
        request_count=20,
        tenant_count=3,
        seed=1729,
        horizon=100,
        minimum_service_time=1,
        maximum_service_time=10,
    )

    first = generate_trace(config)
    second = generate_trace(config)

    assert first == second
    assert trace_sha256(first) == trace_sha256(second)
