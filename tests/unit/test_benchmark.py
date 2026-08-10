import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fairservelab.benchmark import (
    load_scenario,
    run_benchmark_suite,
    validate_scenario,
)
from fairservelab.catalog import materialize_benchmark_suite
from fairservelab.traces import TraceValidationError


def _valid_scenario() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "name": "valid_scenario",
        "description": "A controlled test scenario.",
        "trace": "../traces/trace.csv",
        "simulation": {
            "workers": 1,
            "capacity": 2,
            "horizon": 10,
            "queue_timeout": None,
            "starvation_threshold": 5,
            "drr_quantum": 1,
        },
        "runs": [{"label": "fifo", "scheduler": "fifo"}],
    }


@pytest.mark.parametrize(
    ("mutator", "error_type", "message"),
    [
        (
            lambda payload: payload.update(name="../escape"),
            ValueError,
            "lowercase slug",
        ),
        (lambda payload: payload.update(description=""), ValueError, "description"),
        (lambda payload: payload.update(trace=7), ValueError, "trace"),
        (lambda payload: payload.update(simulation=[]), TypeError, "simulation"),
        (lambda payload: payload.update(runs=[]), ValueError, "nonempty list"),
        (
            lambda payload: payload.update(schema_version=2),
            ValueError,
            "requires trace_sha256",
        ),
        (
            lambda payload: payload.update(schema_version=True),
            ValueError,
            "schema_version must be 1 or 2",
        ),
        (
            lambda payload: payload.update(trace_sha256="NOT-A-DIGEST"),
            ValueError,
            "64 lowercase hex",
        ),
        (
            lambda payload: payload.update(
                runs=[
                    {"label": "same", "scheduler": "fifo"},
                    {"label": "same", "scheduler": "drr"},
                ]
            ),
            ValueError,
            "duplicate scenario run label",
        ),
        (
            lambda payload: payload.update(
                runs=[
                    {
                        "label": "fifo",
                        "scheduler": "fifo",
                        "simulation_overrides": [],
                    }
                ]
            ),
            TypeError,
            "simulation_overrides",
        ),
    ],
)
def test_scenario_validation_rejects_invalid_fields(
    tmp_path: Path,
    mutator: Callable[[dict[str, Any]], None],
    error_type: type[Exception],
    message: str,
) -> None:
    payload = _valid_scenario()
    mutator(payload)
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(error_type, match=message):
        load_scenario(path)


def test_scenario_root_must_be_an_object(tmp_path: Path) -> None:
    path = tmp_path / "scenario.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(TypeError, match="root must be an object"):
        load_scenario(path)


def test_schema_v1_remains_supported_without_pinned_trace(tmp_path: Path) -> None:
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(_valid_scenario()), encoding="utf-8")

    scenario = load_scenario(path)

    assert scenario.schema_version == 1
    assert scenario.expected_trace_sha256 is None


def test_validation_rejects_trace_that_does_not_match_pinned_digest(
    tmp_path: Path,
) -> None:
    scenarios = materialize_benchmark_suite(tmp_path / "benchmarks")
    scenario_path = next(path for path in scenarios if path.stem == "no_contention")
    trace_path = tmp_path / "benchmarks" / "traces" / "no_contention.csv"
    trace_path.write_text(
        trace_path.read_text(encoding="utf-8").replace(
            "r000,tenant-0,0,3,1,1,",
            "r000,tenant-0,0,4,1,1,",
            1,
        ),
        encoding="utf-8",
    )

    with pytest.raises(TraceValidationError, match="SHA-256 mismatch"):
        validate_scenario(scenario_path)


def test_suite_requires_at_least_one_scenario(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no scenario JSON files"):
        run_benchmark_suite(tmp_path / "empty", tmp_path / "results")
