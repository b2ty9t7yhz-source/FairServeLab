"""Tenant-aware round-robin scheduler."""

from __future__ import annotations

from collections import OrderedDict, deque
from typing import Any

from fairservelab.contracts import Request
from fairservelab.schedulers.base import Scheduler, SchedulerError, require_enqueueable


class RoundRobinScheduler(Scheduler):
    """Dispatch one FIFO request per active tenant turn."""

    name = "round_robin"

    def __init__(self) -> None:
        self._queues: dict[str, OrderedDict[str, Request]] = {}
        self._ring: deque[str] = deque()
        self._request_to_tenant: dict[str, str] = {}

    def enqueue(self, request: Request, now: int) -> None:
        require_enqueueable(request, now, set(self._request_to_tenant))
        queue = self._queues.setdefault(request.tenant_id, OrderedDict())
        if not queue:
            self._ring.append(request.tenant_id)
        queue[request.request_id] = request
        self._request_to_tenant[request.request_id] = request.tenant_id

    def dequeue(self, now: int) -> Request | None:
        del now
        if not self._ring:
            return None
        tenant_id = self._ring.popleft()
        queue = self._queues[tenant_id]
        request_id, request = queue.popitem(last=False)
        del self._request_to_tenant[request_id]
        if queue:
            self._ring.append(tenant_id)
        else:
            del self._queues[tenant_id]
        return request

    def remove(self, request_id: str, now: int) -> Request:
        del now
        try:
            tenant_id = self._request_to_tenant.pop(request_id)
        except KeyError as error:
            raise SchedulerError(f"request is not queued: {request_id}") from error
        queue = self._queues[tenant_id]
        request = queue.pop(request_id)
        if not queue:
            del self._queues[tenant_id]
            self._ring.remove(tenant_id)
        return request

    def snapshot(self, now: int) -> dict[str, Any]:
        tenants = []
        for tenant_id in self._ring:
            tenants.append(
                {
                    "tenant_id": tenant_id,
                    "request_ids": list(self._queues[tenant_id]),
                }
            )
        return {"time": now, "tenants": tenants}

    def __len__(self) -> int:
        return len(self._request_to_tenant)
