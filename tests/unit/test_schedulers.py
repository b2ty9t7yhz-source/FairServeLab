from fairservelab.contracts import Request
from fairservelab.schedulers import (
    DeficitRoundRobinScheduler,
    FifoScheduler,
    RoundRobinScheduler,
    SelfClockedFairQueueScheduler,
    StrictPriorityScheduler,
)


def _request(
    request_id: str,
    tenant: str,
    arrival: int = 0,
    service: int = 5,
    priority: int = 1,
    weight: int = 1,
) -> Request:
    return Request(request_id, tenant, arrival, service, priority, weight)


def _drain(scheduler: object) -> list[str]:
    request_ids = []
    while len(scheduler):  # type: ignore[arg-type]
        request = scheduler.dequeue(0)  # type: ignore[attr-defined]
        assert request is not None
        request_ids.append(request.request_id)
    return request_ids


def test_fifo_preserves_enqueue_order() -> None:
    scheduler = FifoScheduler()
    for request in (
        _request("r1", "a"),
        _request("r2", "b"),
        _request("r3", "a"),
    ):
        scheduler.enqueue(request, 0)

    assert _drain(scheduler) == ["r1", "r2", "r3"]


def test_strict_priority_uses_fifo_ties() -> None:
    scheduler = StrictPriorityScheduler()
    for request in (
        _request("low", "a", priority=5),
        _request("high-1", "b", priority=0),
        _request("high-2", "a", priority=0),
    ):
        scheduler.enqueue(request, 0)

    assert _drain(scheduler) == ["high-1", "high-2", "low"]


def test_round_robin_rotates_active_tenants() -> None:
    scheduler = RoundRobinScheduler()
    for request in (
        _request("a1", "a"),
        _request("a2", "a"),
        _request("b1", "b"),
        _request("b2", "b"),
    ):
        scheduler.enqueue(request, 0)

    assert _drain(scheduler) == ["a1", "b1", "a2", "b2"]


def test_round_robin_remove_empty_tenant_preserves_ring() -> None:
    scheduler = RoundRobinScheduler()
    scheduler.enqueue(_request("a1", "a"), 0)
    scheduler.enqueue(_request("b1", "b"), 0)

    assert scheduler.remove("a1", 0).request_id == "a1"
    assert _drain(scheduler) == ["b1"]


def test_drr_carries_deficit_across_rounds() -> None:
    scheduler = DeficitRoundRobinScheduler(quantum=5)
    scheduler.enqueue(_request("a1", "a", service=7), 0)
    scheduler.enqueue(_request("a2", "a", service=7), 0)
    scheduler.enqueue(_request("b1", "b", service=5), 0)

    assert _drain(scheduler) == ["b1", "a1", "a2"]


def test_drr_resets_deficit_after_tenant_becomes_empty() -> None:
    scheduler = DeficitRoundRobinScheduler(quantum=10)
    scheduler.enqueue(_request("a1", "a", service=2), 0)
    assert scheduler.dequeue(0).request_id == "a1"  # type: ignore[union-attr]
    scheduler.enqueue(_request("a2", "a", service=12), 1)

    snapshot = scheduler.snapshot(1)
    assert snapshot["tenants"][0]["deficit"] == 0


def test_drr_grants_weighted_quantum_once_per_tenant_visit() -> None:
    scheduler = DeficitRoundRobinScheduler(quantum=5)
    for index in range(3):
        scheduler.enqueue(_request(f"a{index}", "a", service=5, weight=1), 0)
        scheduler.enqueue(_request(f"b{index}", "b", service=5, weight=2), 0)

    assert _drain(scheduler) == ["a0", "b0", "b1", "a1", "b2", "a2"]


def test_scfq_uses_weighted_finish_tags() -> None:
    scheduler = SelfClockedFairQueueScheduler()
    scheduler.enqueue(_request("a1", "a", service=4, weight=1), 0)
    scheduler.enqueue(_request("a2", "a", service=4, weight=1), 0)
    scheduler.enqueue(_request("b1", "b", service=4, weight=2), 0)

    assert _drain(scheduler) == ["b1", "a1", "a2"]


def test_scfq_remove_skips_stale_heap_entry() -> None:
    scheduler = SelfClockedFairQueueScheduler()
    scheduler.enqueue(_request("a1", "a"), 0)
    scheduler.enqueue(_request("b1", "b"), 0)

    scheduler.remove("a1", 0)

    assert _drain(scheduler) == ["b1"]
