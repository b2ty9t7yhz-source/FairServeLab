"""First-in, first-out scheduler."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from fairservelab.contracts import Request
from fairservelab.schedulers.base import Scheduler, SchedulerError, require_enqueueable


class FifoScheduler(Scheduler):
    """Schedule requests in deterministic enqueue order."""

    name = "fifo"

    def __init__(self) -> None:
        self._requests: OrderedDict[str, Request] = OrderedDict()

    def enqueue(self, request: Request, now: int) -> None:
        require_enqueueable(request, now, set(self._requests))
        self._requests[request.request_id] = request

    def dequeue(self, now: int) -> Request | None:
        del now
        if not self._requests:
            return None
        _, request = self._requests.popitem(last=False)
        return request

    def remove(self, request_id: str, now: int) -> Request:
        del now
        try:
            return self._requests.pop(request_id)
        except KeyError as error:
            raise SchedulerError(f"request is not queued: {request_id}") from error

    def snapshot(self, now: int) -> dict[str, Any]:
        return {"time": now, "request_ids": list(self._requests)}

    def __len__(self) -> int:
        return len(self._requests)
