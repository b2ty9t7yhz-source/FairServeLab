"""Strict-priority scheduler with FIFO tie-breaking."""

from __future__ import annotations

import heapq
from typing import Any

from fairservelab.contracts import Request
from fairservelab.schedulers.base import Scheduler, SchedulerError, require_enqueueable


class StrictPriorityScheduler(Scheduler):
    """Choose the smallest priority value, then arrival and request ID."""

    name = "strict_priority"

    def __init__(self) -> None:
        self._heap: list[tuple[int, int, str, Request]] = []
        self._active: dict[str, Request] = {}

    def enqueue(self, request: Request, now: int) -> None:
        require_enqueueable(request, now, set(self._active))
        self._active[request.request_id] = request
        heapq.heappush(
            self._heap,
            (request.priority, request.arrival_time, request.request_id, request),
        )

    def dequeue(self, now: int) -> Request | None:
        del now
        while self._heap:
            _, _, request_id, request = heapq.heappop(self._heap)
            if self._active.pop(request_id, None) is not None:
                return request
        return None

    def remove(self, request_id: str, now: int) -> Request:
        del now
        try:
            return self._active.pop(request_id)
        except KeyError as error:
            raise SchedulerError(f"request is not queued: {request_id}") from error

    def snapshot(self, now: int) -> dict[str, Any]:
        ordered = sorted(
            self._active.values(),
            key=lambda item: (item.priority, item.arrival_time, item.request_id),
        )
        return {"time": now, "request_ids": [item.request_id for item in ordered]}

    def __len__(self) -> int:
        return len(self._active)
