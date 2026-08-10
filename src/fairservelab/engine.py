"""Deterministic discrete-event simulation engine."""

from __future__ import annotations

import heapq
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from fairservelab.admission import AdmissionDecision, BoundedAdmission
from fairservelab.config import SimulationConfig
from fairservelab.contracts import (
    RejectionReason,
    Request,
    RequestResult,
    RequestState,
    require_transition,
)
from fairservelab.schedulers import Scheduler
from fairservelab.traces import trace_sha256, validate_requests


class SimulationInvariantError(RuntimeError):
    """Raised when engine state violates a V1 invariant."""


class EventType(StrEnum):
    """Structured request events emitted by the simulator."""

    ADMITTED = "admitted"
    QUEUED = "queued"
    REJECTED = "rejected"
    STARTED = "started"
    COMPLETED = "completed"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True, slots=True)
class SimulationEvent:
    """One structured lifecycle event with post-event system counts."""

    time: int
    event_type: EventType
    request_id: str
    tenant_id: str
    state: RequestState
    queued: int
    running: int


@dataclass(frozen=True, slots=True)
class QueueSample:
    """Queue and worker occupancy after all events at a logical time."""

    time: int
    queued: int
    running: int

    @property
    def in_system(self) -> int:
        """Return queued plus running requests."""

        return self.queued + self.running


@dataclass(frozen=True, slots=True)
class ServiceInterval:
    """A half-open simulated service interval for fairness accounting."""

    request_id: str
    tenant_id: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class SimulationRun:
    """Complete deterministic output of one policy replay."""

    policy: str
    config: SimulationConfig
    trace_sha256: str
    results: tuple[RequestResult, ...]
    events: tuple[SimulationEvent, ...]
    queue_samples: tuple[QueueSample, ...]
    service_intervals: tuple[ServiceInterval, ...]


def simulate(
    requests: Iterable[Request],
    *,
    config: SimulationConfig,
    scheduler: Scheduler,
    source_trace_sha256: str | None = None,
) -> SimulationRun:
    """Replay requests using fixed event ordering and drain admitted work."""

    ordered = validate_requests(requests)
    if ordered[-1].arrival_time > config.horizon:
        raise ValueError("all request arrivals must be within the horizon")

    admission = BoundedAdmission(config.capacity)
    states: dict[str, RequestState] = {
        request.request_id: RequestState.ARRIVED for request in ordered
    }
    events: list[SimulationEvent] = []
    results: dict[str, RequestResult] = {}
    samples: list[QueueSample] = [QueueSample(time=0, queued=0, running=0)]
    intervals: list[ServiceInterval] = []
    running: list[tuple[int, str, int, Request]] = []
    timeouts: list[tuple[int, str]] = []
    by_id = {request.request_id: request for request in ordered}
    arrival_index = 0

    while arrival_index < len(ordered) or running or len(scheduler) or timeouts:
        next_times: list[int] = []
        if arrival_index < len(ordered):
            next_times.append(ordered[arrival_index].arrival_time)
        if running:
            next_times.append(running[0][0])
        if timeouts:
            next_times.append(timeouts[0][0])
        if not next_times:
            break
        now = min(next_times)

        while running and running[0][0] == now:
            completion_time, request_id, start_time, request = heapq.heappop(running)
            _transition(states, request_id, RequestState.COMPLETED)
            result = RequestResult(
                request=request,
                state=RequestState.COMPLETED,
                start_time=start_time,
                completion_time=completion_time,
            )
            _store_result(results, result)
            _record_event(
                events,
                scheduler,
                running,
                now,
                EventType.COMPLETED,
                request,
                RequestState.COMPLETED,
            )

        while timeouts and timeouts[0][0] == now:
            timeout_time, request_id = heapq.heappop(timeouts)
            if states[request_id] is not RequestState.QUEUED:
                continue
            request = scheduler.remove(request_id, now)
            _transition(states, request_id, RequestState.TIMED_OUT)
            result = RequestResult(
                request=request,
                state=RequestState.TIMED_OUT,
                timeout_time=timeout_time,
            )
            _store_result(results, result)
            _record_event(
                events,
                scheduler,
                running,
                now,
                EventType.TIMED_OUT,
                request,
                RequestState.TIMED_OUT,
            )

        while (
            arrival_index < len(ordered) and ordered[arrival_index].arrival_time == now
        ):
            request = ordered[arrival_index]
            arrival_index += 1
            decision = admission.decide(queued=len(scheduler), running=len(running))
            if decision is AdmissionDecision.REJECT_CAPACITY:
                _transition(states, request.request_id, RequestState.REJECTED)
                result = RequestResult(
                    request=request,
                    state=RequestState.REJECTED,
                    rejection_reason=RejectionReason.CAPACITY,
                )
                _store_result(results, result)
                _record_event(
                    events,
                    scheduler,
                    running,
                    now,
                    EventType.REJECTED,
                    request,
                    RequestState.REJECTED,
                )
                continue

            _transition(states, request.request_id, RequestState.ADMITTED)
            _record_event(
                events,
                scheduler,
                running,
                now,
                EventType.ADMITTED,
                request,
                RequestState.ADMITTED,
            )
            _transition(states, request.request_id, RequestState.QUEUED)
            scheduler.enqueue(request, now)
            if config.queue_timeout is not None:
                heapq.heappush(
                    timeouts,
                    (request.arrival_time + config.queue_timeout, request.request_id),
                )
            _record_event(
                events,
                scheduler,
                running,
                now,
                EventType.QUEUED,
                request,
                RequestState.QUEUED,
            )

        while len(running) < config.workers and len(scheduler):
            next_request = scheduler.dequeue(now)
            if next_request is None:
                raise SimulationInvariantError("nonempty scheduler returned no request")
            _transition(states, next_request.request_id, RequestState.RUNNING)
            completion_time = now + next_request.service_time
            heapq.heappush(
                running,
                (completion_time, next_request.request_id, now, next_request),
            )
            intervals.append(
                ServiceInterval(
                    request_id=next_request.request_id,
                    tenant_id=next_request.tenant_id,
                    start=now,
                    end=completion_time,
                )
            )
            _record_event(
                events,
                scheduler,
                running,
                now,
                EventType.STARTED,
                next_request,
                RequestState.RUNNING,
            )

        _check_counts(scheduler, running, config)
        sample = QueueSample(time=now, queued=len(scheduler), running=len(running))
        if samples[-1].time == now:
            samples[-1] = sample
        else:
            samples.append(sample)

    if len(results) != len(ordered):
        unresolved = sorted(set(by_id) - set(results))
        raise SimulationInvariantError(f"unresolved requests: {unresolved}")
    if running or len(scheduler):
        raise SimulationInvariantError("simulation ended with active work")

    ordered_results = tuple(results[item.request_id] for item in ordered)
    return SimulationRun(
        policy=scheduler.name,
        config=config,
        trace_sha256=source_trace_sha256 or trace_sha256(ordered),
        results=ordered_results,
        events=tuple(events),
        queue_samples=tuple(samples),
        service_intervals=tuple(intervals),
    )


def _transition(
    states: dict[str, RequestState], request_id: str, target: RequestState
) -> None:
    current = states[request_id]
    require_transition(current, target)
    states[request_id] = target


def _store_result(results: dict[str, RequestResult], result: RequestResult) -> None:
    request_id = result.request.request_id
    if request_id in results:
        raise SimulationInvariantError(f"duplicate terminal result: {request_id}")
    results[request_id] = result


def _record_event(
    events: list[SimulationEvent],
    scheduler: Scheduler,
    running: list[tuple[int, str, int, Request]],
    now: int,
    event_type: EventType,
    request: Request,
    state: RequestState,
) -> None:
    events.append(
        SimulationEvent(
            time=now,
            event_type=event_type,
            request_id=request.request_id,
            tenant_id=request.tenant_id,
            state=state,
            queued=len(scheduler),
            running=len(running),
        )
    )


def _check_counts(
    scheduler: Scheduler,
    running: list[tuple[int, str, int, Request]],
    config: SimulationConfig,
) -> None:
    if len(running) > config.workers:
        raise SimulationInvariantError("running count exceeds worker count")
    if len(scheduler) + len(running) > config.capacity:
        raise SimulationInvariantError("in-system count exceeds capacity")
