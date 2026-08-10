import pytest

from fairservelab.config import SimulationConfig
from fairservelab.contracts import Request, RequestState
from fairservelab.engine import EventType, simulate
from fairservelab.metrics import calculate_metrics
from fairservelab.schedulers import FifoScheduler


def _config(**overrides: int | None) -> SimulationConfig:
    values: dict[str, int | None] = {
        "workers": 1,
        "capacity": 2,
        "horizon": 40,
        "queue_timeout": 10,
        "starvation_threshold": 10,
        "drr_quantum": 5,
    }
    values.update(overrides)
    return SimulationConfig(**values)  # type: ignore[arg-type]


def test_same_timestamp_order_is_completion_timeout_arrival_dispatch() -> None:
    requests = (
        Request("r1-running", "a", 0, 10, 0, 1),
        Request("r2-timeout", "b", 0, 10, 0, 1),
        Request("r3-arrival", "c", 10, 5, 0, 1),
    )

    run = simulate(requests, config=_config(), scheduler=FifoScheduler())
    at_ten = [event.event_type for event in run.events if event.time == 10]

    assert at_ten == [
        EventType.COMPLETED,
        EventType.TIMED_OUT,
        EventType.ADMITTED,
        EventType.QUEUED,
        EventType.STARTED,
    ]
    assert [result.state for result in run.results] == [
        RequestState.COMPLETED,
        RequestState.TIMED_OUT,
        RequestState.COMPLETED,
    ]


def test_capacity_rejection_never_enters_queue() -> None:
    requests = tuple(Request(f"r{index}", "a", 0, 10, 0, 1) for index in range(3))

    run = simulate(
        requests,
        config=_config(queue_timeout=None),
        scheduler=FifoScheduler(),
    )

    assert [result.state for result in run.results].count(RequestState.REJECTED) == 1
    rejected_id = next(
        result.request.request_id
        for result in run.results
        if result.state is RequestState.REJECTED
    )
    assert not any(
        event.request_id == rejected_id and event.event_type is EventType.QUEUED
        for event in run.events
    )


def test_metrics_use_fixed_horizon_and_nearest_rank() -> None:
    requests = (
        Request("r1", "a", 0, 5, 0, 1, deadline=4),
        Request("r2", "b", 0, 5, 0, 1, deadline=20),
    )
    run = simulate(
        requests,
        config=_config(capacity=2, horizon=5, queue_timeout=None),
        scheduler=FifoScheduler(),
    )

    report = calculate_metrics(run)

    assert report.summary.completed_by_horizon == 1
    assert report.summary.completed_total == 2
    assert report.summary.throughput_per_second == pytest.approx(200_000)
    assert report.summary.latency_p50 == 5
    assert report.summary.latency_p95 == 10
    assert report.summary.deadline_misses == 1
    assert report.summary.jain_fairness == 0.5
