"""Weighted deficit round-robin scheduler."""

from __future__ import annotations

from collections import OrderedDict, deque
from typing import Any

from fairservelab.contracts import Request
from fairservelab.schedulers.base import Scheduler, SchedulerError, require_enqueueable


class DeficitRoundRobinScheduler(Scheduler):
    """Use request service time as offline cost and preserve unused deficit."""

    name = "drr"

    def __init__(self, *, quantum: int) -> None:
        if isinstance(quantum, bool) or not isinstance(quantum, int):
            raise TypeError("quantum must be an integer")
        if quantum <= 0:
            raise ValueError("quantum must be greater than zero")
        self.quantum = quantum
        self._queues: dict[str, OrderedDict[str, Request]] = {}
        self._ring: deque[str] = deque()
        self._deficits: dict[str, int] = {}
        self._weights: dict[str, int] = {}
        self._request_to_tenant: dict[str, str] = {}
        self._quantum_granted: set[str] = set()

    def enqueue(self, request: Request, now: int) -> None:
        require_enqueueable(request, now, set(self._request_to_tenant))
        previous_weight = self._weights.setdefault(request.tenant_id, request.weight)
        if previous_weight != request.weight:
            raise SchedulerError(f"tenant {request.tenant_id} has inconsistent weights")
        queue = self._queues.setdefault(request.tenant_id, OrderedDict())
        if not queue:
            self._ring.append(request.tenant_id)
            self._deficits[request.tenant_id] = 0
        queue[request.request_id] = request
        self._request_to_tenant[request.request_id] = request.tenant_id

    def dequeue(self, now: int) -> Request | None:
        del now
        while self._ring:
            tenant_id = self._ring[0]
            queue = self._queues[tenant_id]
            head = next(iter(queue.values()))
            if tenant_id not in self._quantum_granted:
                self._deficits[tenant_id] += self.quantum * self._weights[tenant_id]
                self._quantum_granted.add(tenant_id)
            if head.service_time > self._deficits[tenant_id]:
                self._quantum_granted.remove(tenant_id)
                self._ring.rotate(-1)
                continue

            request_id, request = queue.popitem(last=False)
            del self._request_to_tenant[request_id]
            self._deficits[tenant_id] -= request.service_time
            if not queue:
                self._ring.popleft()
                self._remove_tenant(tenant_id)
            else:
                next_request = next(iter(queue.values()))
                if next_request.service_time > self._deficits[tenant_id]:
                    self._quantum_granted.remove(tenant_id)
                    self._ring.rotate(-1)
            return request
        return None

    def remove(self, request_id: str, now: int) -> Request:
        del now
        try:
            tenant_id = self._request_to_tenant.pop(request_id)
        except KeyError as error:
            raise SchedulerError(f"request is not queued: {request_id}") from error
        queue = self._queues[tenant_id]
        request = queue.pop(request_id)
        if not queue:
            self._ring.remove(tenant_id)
            self._remove_tenant(tenant_id)
        elif self._ring[0] == tenant_id:
            next_request = next(iter(queue.values()))
            if next_request.service_time > self._deficits[tenant_id]:
                self._quantum_granted.discard(tenant_id)
                self._ring.rotate(-1)
        return request

    def snapshot(self, now: int) -> dict[str, Any]:
        tenants = []
        for tenant_id in self._ring:
            tenants.append(
                {
                    "tenant_id": tenant_id,
                    "deficit": self._deficits[tenant_id],
                    "weight": self._weights[tenant_id],
                    "request_ids": list(self._queues[tenant_id]),
                }
            )
        return {"time": now, "quantum": self.quantum, "tenants": tenants}

    def __len__(self) -> int:
        return len(self._request_to_tenant)

    def _remove_tenant(self, tenant_id: str) -> None:
        del self._queues[tenant_id]
        del self._deficits[tenant_id]
        del self._weights[tenant_id]
        self._quantum_granted.discard(tenant_id)
