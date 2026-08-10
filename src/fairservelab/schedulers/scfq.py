"""Self-clocked fair queueing for offline request traces."""

from __future__ import annotations

import heapq
from fractions import Fraction
from typing import Any

from fairservelab.contracts import Request
from fairservelab.schedulers.base import Scheduler, SchedulerError, require_enqueueable


class SelfClockedFairQueueScheduler(Scheduler):
    """Order requests by exact weighted virtual finish tags."""

    name = "scfq"

    def __init__(self) -> None:
        self._heap: list[tuple[Fraction, int, str, Request]] = []
        self._active: dict[str, tuple[Request, Fraction]] = {}
        self._last_finish: dict[str, Fraction] = {}
        self._weights: dict[str, int] = {}
        self._virtual_time = Fraction(0)

    def enqueue(self, request: Request, now: int) -> None:
        require_enqueueable(request, now, set(self._active))
        previous_weight = self._weights.setdefault(request.tenant_id, request.weight)
        if previous_weight != request.weight:
            raise SchedulerError(f"tenant {request.tenant_id} has inconsistent weights")
        previous_finish = self._last_finish.get(request.tenant_id, Fraction(0))
        finish = max(previous_finish, self._virtual_time) + Fraction(
            request.service_time, request.weight
        )
        self._last_finish[request.tenant_id] = finish
        self._active[request.request_id] = (request, finish)
        heapq.heappush(
            self._heap,
            (finish, request.arrival_time, request.request_id, request),
        )

    def dequeue(self, now: int) -> Request | None:
        del now
        while self._heap:
            finish, _, request_id, request = heapq.heappop(self._heap)
            if self._active.pop(request_id, None) is not None:
                self._virtual_time = finish
                return request
        return None

    def remove(self, request_id: str, now: int) -> Request:
        del now
        try:
            request, _ = self._active.pop(request_id)
        except KeyError as error:
            raise SchedulerError(f"request is not queued: {request_id}") from error
        return request

    def snapshot(self, now: int) -> dict[str, Any]:
        ordered = sorted(
            self._active.values(),
            key=lambda item: (
                item[1],
                item[0].arrival_time,
                item[0].request_id,
            ),
        )
        return {
            "time": now,
            "virtual_time": str(self._virtual_time),
            "requests": [
                {"request_id": request.request_id, "finish_tag": str(finish)}
                for request, finish in ordered
            ],
        }

    def __len__(self) -> int:
        return len(self._active)
