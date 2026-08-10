"""Scheduler interface shared by all V1 policies."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from fairservelab.contracts import Request


class SchedulerError(ValueError):
    """Raised when scheduler state would become inconsistent."""


class Scheduler(ABC):
    """A deterministic, work-conserving request scheduler."""

    name: str

    @abstractmethod
    def enqueue(self, request: Request, now: int) -> None:
        """Add an admitted request."""

    @abstractmethod
    def dequeue(self, now: int) -> Request | None:
        """Return the next request or ``None`` when empty."""

    @abstractmethod
    def remove(self, request_id: str, now: int) -> Request:
        """Remove a queued request by ID."""

    @abstractmethod
    def snapshot(self, now: int) -> dict[str, Any]:
        """Return deterministic diagnostic state."""

    @abstractmethod
    def __len__(self) -> int:
        """Return the number of queued requests."""


def require_enqueueable(
    request: Request, now: int, active_request_ids: set[str]
) -> None:
    """Validate common scheduler enqueue preconditions."""

    if not isinstance(request, Request):
        raise TypeError("request must be a Request")
    if isinstance(now, bool) or not isinstance(now, int):
        raise TypeError("now must be an integer")
    if now < request.arrival_time:
        raise SchedulerError("request cannot be enqueued before arrival")
    if request.request_id in active_request_ids:
        raise SchedulerError(f"request already queued: {request.request_id}")
