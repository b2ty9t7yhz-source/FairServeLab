"""Materialize the controlled V1 benchmark scenario catalog."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fairservelab import __version__
from fairservelab.config import SchedulerName
from fairservelab.contracts import Request
from fairservelab.traces import write_trace


def materialize_benchmark_suite(root: str | Path) -> tuple[Path, ...]:
    """Write deterministic synthetic traces, manifests, and scenario JSON."""

    benchmark_root = Path(root)
    trace_directory = benchmark_root / "traces"
    scenario_directory = benchmark_root / "scenarios"
    trace_directory.mkdir(parents=True, exist_ok=True)
    scenario_directory.mkdir(parents=True, exist_ok=True)

    definitions = _definitions()
    scenario_paths = []
    for definition in definitions:
        name = definition["name"]
        requests = definition["requests"]()
        trace_path = trace_directory / f"{name}.csv"
        digest = write_trace(trace_path, requests)
        _write_json(
            trace_directory / f"{name}.manifest.json",
            {
                "schema_version": 1,
                "software_version": __version__,
                "source": "fairservelab_builtin_synthetic_suite",
                "seed": None,
                "generation_method": "deterministic_handcrafted",
                "trace_sha256": digest,
                "request_count": len(requests),
                "contains_patient_data": False,
            },
        )
        scenario_path = scenario_directory / f"{name}.json"
        _write_json(
            scenario_path,
            {
                "schema_version": 2,
                "name": name,
                "description": definition["description"],
                "trace": f"../traces/{name}.csv",
                "trace_sha256": digest,
                "simulation": definition["simulation"],
                "runs": definition["runs"],
            },
        )
        scenario_paths.append(scenario_path)
    return tuple(scenario_paths)


def _definitions() -> list[dict[str, Any]]:
    all_policies = [
        {"label": policy.value, "scheduler": policy.value} for policy in SchedulerName
    ]
    return [
        _definition(
            "no_contention",
            "Low load sanity check where policies should have little opportunity "
            "to differ.",
            _no_contention,
            _config(workers=2, capacity=20, horizon=200, queue_timeout=100),
            all_policies,
        ),
        _definition(
            "burst_overload",
            "A synchronized burst that exercises bounded admission and queue timeouts.",
            _burst_overload,
            _config(workers=2, capacity=12, horizon=80, queue_timeout=30),
            all_policies,
        ),
        _definition(
            "noisy_neighbor",
            "One tenant submits substantially more work than two peers.",
            _noisy_neighbor,
            _config(workers=1, capacity=80, horizon=100, queue_timeout=None),
            all_policies,
        ),
        _definition(
            "head_of_line",
            "Long requests and short requests expose head-of-line blocking.",
            _head_of_line,
            _config(workers=1, capacity=60, horizon=120, queue_timeout=None),
            all_policies,
        ),
        _definition(
            "priority_starvation",
            "A low-priority request competes with sustained high-priority work.",
            _priority_starvation,
            _config(
                workers=1,
                capacity=60,
                horizon=90,
                queue_timeout=50,
                starvation_threshold=30,
            ),
            all_policies,
        ),
        _definition(
            "weighted_saturation",
            "Continuously backlogged tenants use weights 1:2:4.",
            _weighted_saturation,
            _config(
                workers=1,
                capacity=100,
                horizon=150,
                queue_timeout=None,
                drr_quantum=5,
            ),
            all_policies,
        ),
        _definition(
            "heterogeneous_cost",
            "Equal request counts have substantially different service costs.",
            _heterogeneous_cost,
            _config(
                workers=1,
                capacity=80,
                horizon=180,
                queue_timeout=None,
                drr_quantum=20,
            ),
            all_policies,
        ),
        _definition(
            "mixed_deadlines",
            "Requests include feasible, tight, impossible, and absent deadlines.",
            _mixed_deadlines,
            _config(workers=2, capacity=60, horizon=120, queue_timeout=60),
            all_policies,
        ),
        _definition(
            "admission_sweep",
            "FIFO is held fixed while only the bounded-admission capacity changes.",
            _admission_sweep,
            _config(workers=2, capacity=30, horizon=120, queue_timeout=80),
            [
                {
                    "label": "fifo-k2",
                    "scheduler": "fifo",
                    "simulation_overrides": {"capacity": 2},
                },
                {
                    "label": "fifo-k6",
                    "scheduler": "fifo",
                    "simulation_overrides": {"capacity": 6},
                },
                {
                    "label": "fifo-k30",
                    "scheduler": "fifo",
                    "simulation_overrides": {"capacity": 30},
                },
            ],
        ),
        _definition(
            "idle_credit_reset",
            "A tenant becomes idle and later returns, testing fair-policy "
            "credit semantics.",
            _idle_credit_reset,
            _config(
                workers=1,
                capacity=50,
                horizon=180,
                queue_timeout=None,
                drr_quantum=10,
            ),
            all_policies,
        ),
        _definition(
            "simultaneous_events",
            "Completion, timeout, and arrival share a timestamp to verify "
            "event ordering.",
            _simultaneous_events,
            _config(workers=1, capacity=2, horizon=40, queue_timeout=10),
            all_policies,
        ),
    ]


def _definition(
    name: str,
    description: str,
    requests: Callable[[], tuple[Request, ...]],
    simulation: dict[str, Any],
    runs: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "requests": requests,
        "simulation": simulation,
        "runs": runs,
    }


def _config(
    *,
    workers: int,
    capacity: int,
    horizon: int,
    queue_timeout: int | None,
    starvation_threshold: int = 40,
    drr_quantum: int = 10,
) -> dict[str, Any]:
    return {
        "workers": workers,
        "capacity": capacity,
        "horizon": horizon,
        "queue_timeout": queue_timeout,
        "starvation_threshold": starvation_threshold,
        "drr_quantum": drr_quantum,
    }


def _request(
    request_id: str,
    tenant_id: str,
    arrival: int,
    service: int,
    *,
    priority: int = 1,
    weight: int = 1,
    deadline: int | None = None,
) -> Request:
    return Request(
        request_id=request_id,
        tenant_id=tenant_id,
        arrival_time=arrival,
        service_time=service,
        priority=priority,
        weight=weight,
        deadline=deadline,
    )


def _no_contention() -> tuple[Request, ...]:
    return tuple(
        _request(f"r{index:03d}", f"tenant-{index % 3}", index * 10, 3)
        for index in range(15)
    )


def _burst_overload() -> tuple[Request, ...]:
    return tuple(
        _request(
            f"r{index:03d}",
            f"tenant-{index % 3}",
            0,
            5 + (index % 3) * 3,
        )
        for index in range(30)
    )


def _noisy_neighbor() -> tuple[Request, ...]:
    requests = [_request(f"a{index:03d}", "tenant-a", index, 4) for index in range(30)]
    for index in range(10):
        requests.append(_request(f"b{index:03d}", "tenant-b", index * 3, 4))
        requests.append(_request(f"c{index:03d}", "tenant-c", index * 3, 4))
    return tuple(requests)


def _head_of_line() -> tuple[Request, ...]:
    requests = [_request("a-long-000", "tenant-a", 0, 50)]
    requests.extend(
        _request(f"a-long-{index:03d}", "tenant-a", index, 25) for index in range(1, 6)
    )
    requests.extend(
        _request(f"b-short-{index:03d}", "tenant-b", index, 2) for index in range(20)
    )
    return tuple(requests)


def _priority_starvation() -> tuple[Request, ...]:
    requests = [_request("z-low", "tenant-low", 0, 5, priority=10)]
    requests.extend(
        _request(f"a-high-{index:03d}", "tenant-high", index, 3, priority=0)
        for index in range(25)
    )
    return tuple(requests)


def _weighted_saturation() -> tuple[Request, ...]:
    requests: list[Request] = []
    for tenant, weight in (("tenant-a", 1), ("tenant-b", 2), ("tenant-c", 4)):
        requests.extend(
            _request(f"{tenant}-{index:03d}", tenant, 0, 5, weight=weight)
            for index in range(20)
        )
    return tuple(requests)


def _heterogeneous_cost() -> tuple[Request, ...]:
    requests = []
    for index in range(15):
        requests.append(_request(f"a{index:03d}", "tenant-a", 0, 20))
        requests.append(_request(f"b{index:03d}", "tenant-b", 0, 2))
        requests.append(_request(f"c{index:03d}", "tenant-c", 0, 8))
    return tuple(requests)


def _mixed_deadlines() -> tuple[Request, ...]:
    requests = []
    for index in range(30):
        arrival = index * 2
        service = 5 if index % 2 == 0 else 15
        deadline = None
        if index % 3 == 0:
            deadline = arrival + service + 10
        elif index % 3 == 1:
            deadline = arrival + max(1, service - 2)
        requests.append(
            _request(
                f"r{index:03d}",
                f"tenant-{index % 3}",
                arrival,
                service,
                deadline=deadline,
            )
        )
    return tuple(requests)


def _admission_sweep() -> tuple[Request, ...]:
    return tuple(
        _request(f"r{index:03d}", f"tenant-{index % 3}", 0, 10) for index in range(30)
    )


def _idle_credit_reset() -> tuple[Request, ...]:
    requests = [_request("a-first", "tenant-a", 0, 8, weight=2)]
    requests.extend(
        _request(f"b{index:03d}", "tenant-b", index * 5, 8, weight=1)
        for index in range(20)
    )
    requests.extend(
        _request(f"a-return-{index:03d}", "tenant-a", 100, 8, weight=2)
        for index in range(5)
    )
    return tuple(requests)


def _simultaneous_events() -> tuple[Request, ...]:
    return (
        _request("r1-running", "tenant-a", 0, 10),
        _request("r2-timeout", "tenant-b", 0, 10),
        _request("r3-arrival", "tenant-c", 10, 5),
    )


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
