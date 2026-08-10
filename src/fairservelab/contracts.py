"""Immutable request, lifecycle, and terminal-result contracts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final


class RequestState(StrEnum):
    """A state in the V1 request lifecycle."""

    ARRIVED = "arrived"
    ADMITTED = "admitted"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    REJECTED = "rejected"
    TIMED_OUT = "timed_out"


class RejectionReason(StrEnum):
    """A structured reason for rejecting a request before admission."""

    CAPACITY = "capacity"


class InvalidStateTransition(ValueError):
    """Raised when a request lifecycle transition is not legal."""


TERMINAL_STATES: Final[frozenset[RequestState]] = frozenset(
    {
        RequestState.COMPLETED,
        RequestState.REJECTED,
        RequestState.TIMED_OUT,
    }
)

_VALID_TRANSITIONS: Final[dict[RequestState, frozenset[RequestState]]] = {
    RequestState.ARRIVED: frozenset({RequestState.ADMITTED, RequestState.REJECTED}),
    RequestState.ADMITTED: frozenset({RequestState.QUEUED}),
    RequestState.QUEUED: frozenset({RequestState.RUNNING, RequestState.TIMED_OUT}),
    RequestState.RUNNING: frozenset({RequestState.COMPLETED}),
    RequestState.COMPLETED: frozenset(),
    RequestState.REJECTED: frozenset(),
    RequestState.TIMED_OUT: frozenset(),
}


def can_transition(current: RequestState, target: RequestState) -> bool:
    """Return whether ``current -> target`` is a legal lifecycle transition."""

    _require_enum("current", current, RequestState)
    _require_enum("target", target, RequestState)
    return target in _VALID_TRANSITIONS[current]


def require_transition(current: RequestState, target: RequestState) -> None:
    """Raise ``InvalidStateTransition`` unless the transition is legal."""

    if not can_transition(current, target):
        raise InvalidStateTransition(
            f"Illegal request state transition: {current.value} -> {target.value}"
        )


@dataclass(frozen=True, slots=True)
class Request:
    """An immutable request from a validated V1 workload trace."""

    request_id: str
    tenant_id: str
    arrival_time: int
    service_time: int
    priority: int
    weight: int
    deadline: int | None = None

    def __post_init__(self) -> None:
        _require_nonblank("request_id", self.request_id)
        _require_nonblank("tenant_id", self.tenant_id)
        _require_integer("arrival_time", self.arrival_time, minimum=0)
        _require_integer("service_time", self.service_time, minimum=1)
        _require_integer("priority", self.priority, minimum=0)
        _require_integer("weight", self.weight, minimum=1)

        if self.deadline is not None:
            _require_integer("deadline", self.deadline, minimum=0)
            if self.deadline < self.arrival_time:
                raise ValueError("deadline cannot precede arrival_time")


@dataclass(frozen=True, slots=True)
class RequestResult:
    """The immutable terminal result for exactly one request."""

    request: Request
    state: RequestState
    start_time: int | None = None
    completion_time: int | None = None
    timeout_time: int | None = None
    rejection_reason: RejectionReason | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.request, Request):
            raise TypeError("request must be a Request")
        _require_enum("state", self.state, RequestState)
        if self.state not in TERMINAL_STATES:
            raise ValueError("RequestResult requires a terminal request state")

        for name, value in (
            ("start_time", self.start_time),
            ("completion_time", self.completion_time),
            ("timeout_time", self.timeout_time),
        ):
            if value is not None:
                _require_integer(name, value, minimum=0)

        if self.rejection_reason is not None:
            _require_enum("rejection_reason", self.rejection_reason, RejectionReason)

        if self.state is RequestState.COMPLETED:
            self._validate_completed()
        elif self.state is RequestState.REJECTED:
            self._validate_rejected()
        else:
            self._validate_timed_out()

    @property
    def admitted(self) -> bool:
        """Return whether the request entered the system."""

        return self.state is not RequestState.REJECTED

    @property
    def terminal_time(self) -> int:
        """Return the logical time at which the terminal outcome occurred."""

        if self.state is RequestState.COMPLETED:
            assert self.completion_time is not None
            return self.completion_time
        if self.state is RequestState.TIMED_OUT:
            assert self.timeout_time is not None
            return self.timeout_time
        return self.request.arrival_time

    @property
    def deadline_missed(self) -> bool:
        """Return the deadline outcome derived from this terminal result."""

        if self.request.deadline is None or self.state is RequestState.REJECTED:
            return False
        if self.state is RequestState.TIMED_OUT:
            return True
        assert self.completion_time is not None
        return self.completion_time > self.request.deadline

    @property
    def latency(self) -> int | None:
        """Return completed response time, or ``None`` for other outcomes."""

        if self.state is not RequestState.COMPLETED:
            return None
        assert self.completion_time is not None
        return self.completion_time - self.request.arrival_time

    @property
    def queue_delay(self) -> int | None:
        """Return completed queueing delay, or ``None`` for other outcomes."""

        if self.state is not RequestState.COMPLETED:
            return None
        assert self.start_time is not None
        return self.start_time - self.request.arrival_time

    def _validate_completed(self) -> None:
        if self.start_time is None or self.completion_time is None:
            raise ValueError("completed result requires start_time and completion_time")
        if self.start_time < self.request.arrival_time:
            raise ValueError("start_time cannot precede arrival_time")
        expected_completion = self.start_time + self.request.service_time
        if self.completion_time != expected_completion:
            raise ValueError("completion_time must equal start_time + service_time")
        if self.timeout_time is not None or self.rejection_reason is not None:
            raise ValueError(
                "completed result cannot include timeout or rejection fields"
            )

    def _validate_rejected(self) -> None:
        if self.rejection_reason is None:
            raise ValueError("rejected result requires rejection_reason")
        if any(
            value is not None
            for value in (self.start_time, self.completion_time, self.timeout_time)
        ):
            raise ValueError("rejected result cannot include execution times")

    def _validate_timed_out(self) -> None:
        if self.timeout_time is None:
            raise ValueError("timed-out result requires timeout_time")
        if self.timeout_time < self.request.arrival_time:
            raise ValueError("timeout_time cannot precede arrival_time")
        if self.start_time is not None or self.completion_time is not None:
            raise ValueError("timed-out result cannot include execution times")
        if self.rejection_reason is not None:
            raise ValueError("timed-out result cannot include rejection_reason")


def _require_nonblank(name: str, value: object) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.strip():
        raise ValueError(f"{name} must not be blank")


def _require_integer(name: str, value: object, *, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")


def _require_enum(name: str, value: object, enum_type: type[StrEnum]) -> None:
    if not isinstance(value, enum_type):
        raise TypeError(f"{name} must be a {enum_type.__name__}")
