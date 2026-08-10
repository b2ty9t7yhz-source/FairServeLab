from dataclasses import FrozenInstanceError

import pytest

from fairservelab import (
    InvalidStateTransition,
    RejectionReason,
    Request,
    RequestResult,
    RequestState,
    can_transition,
    require_transition,
)


@pytest.fixture
def sample_request() -> Request:
    return Request(
        request_id="request-001",
        tenant_id="lab-a",
        arrival_time=100,
        service_time=25,
        priority=1,
        weight=2,
        deadline=140,
    )


def test_request_is_immutable(sample_request: Request) -> None:
    with pytest.raises(FrozenInstanceError):
        sample_request.priority = 0  # type: ignore[misc]


@pytest.mark.parametrize("field", ["request_id", "tenant_id"])
def test_request_rejects_blank_identifiers(field: str) -> None:
    values = {
        "request_id": "request-001",
        "tenant_id": "lab-a",
        "arrival_time": 0,
        "service_time": 1,
        "priority": 0,
        "weight": 1,
    }
    values[field] = "   "

    with pytest.raises(ValueError, match="must not be blank"):
        Request(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "value", "error_type"),
    [
        ("arrival_time", -1, ValueError),
        ("service_time", 0, ValueError),
        ("priority", -1, ValueError),
        ("weight", 0, ValueError),
        ("arrival_time", True, TypeError),
        ("service_time", 1.5, TypeError),
    ],
)
def test_request_rejects_invalid_numeric_fields(
    field: str, value: object, error_type: type[Exception]
) -> None:
    values = {
        "request_id": "request-001",
        "tenant_id": "lab-a",
        "arrival_time": 0,
        "service_time": 1,
        "priority": 0,
        "weight": 1,
    }
    values[field] = value

    with pytest.raises(error_type):
        Request(**values)  # type: ignore[arg-type]


def test_request_rejects_deadline_before_arrival() -> None:
    with pytest.raises(ValueError, match="deadline cannot precede arrival_time"):
        Request("request-001", "lab-a", 10, 5, 0, 1, deadline=9)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (RequestState.ARRIVED, RequestState.ADMITTED),
        (RequestState.ARRIVED, RequestState.REJECTED),
        (RequestState.ADMITTED, RequestState.QUEUED),
        (RequestState.QUEUED, RequestState.RUNNING),
        (RequestState.QUEUED, RequestState.TIMED_OUT),
        (RequestState.RUNNING, RequestState.COMPLETED),
    ],
)
def test_legal_transitions(current: RequestState, target: RequestState) -> None:
    assert can_transition(current, target)
    assert require_transition(current, target) is None


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (RequestState.ARRIVED, RequestState.RUNNING),
        (RequestState.ADMITTED, RequestState.COMPLETED),
        (RequestState.QUEUED, RequestState.REJECTED),
        (RequestState.COMPLETED, RequestState.RUNNING),
        (RequestState.REJECTED, RequestState.QUEUED),
        (RequestState.TIMED_OUT, RequestState.RUNNING),
    ],
)
def test_illegal_transitions_raise(current: RequestState, target: RequestState) -> None:
    assert not can_transition(current, target)
    with pytest.raises(InvalidStateTransition):
        require_transition(current, target)


def test_completed_result_derives_metrics(sample_request: Request) -> None:
    result = RequestResult(
        request=sample_request,
        state=RequestState.COMPLETED,
        start_time=110,
        completion_time=135,
    )

    assert result.admitted
    assert result.terminal_time == 135
    assert result.latency == 35
    assert result.queue_delay == 10
    assert not result.deadline_missed


def test_completed_result_rejects_incorrect_duration(
    sample_request: Request,
) -> None:
    with pytest.raises(
        ValueError, match=r"completion_time must equal start_time \+ service_time"
    ):
        RequestResult(
            request=sample_request,
            state=RequestState.COMPLETED,
            start_time=110,
            completion_time=136,
        )


def test_rejected_result_requires_structured_reason(
    sample_request: Request,
) -> None:
    result = RequestResult(
        request=sample_request,
        state=RequestState.REJECTED,
        rejection_reason=RejectionReason.CAPACITY,
    )

    assert not result.admitted
    assert result.terminal_time == sample_request.arrival_time
    assert result.latency is None
    assert not result.deadline_missed


def test_rejected_result_cannot_have_execution_time(
    sample_request: Request,
) -> None:
    with pytest.raises(ValueError, match="cannot include execution times"):
        RequestResult(
            request=sample_request,
            state=RequestState.REJECTED,
            start_time=110,
            rejection_reason=RejectionReason.CAPACITY,
        )


def test_timed_out_result_is_admitted_and_misses_deadline(
    sample_request: Request,
) -> None:
    result = RequestResult(
        request=sample_request,
        state=RequestState.TIMED_OUT,
        timeout_time=120,
    )

    assert result.admitted
    assert result.terminal_time == 120
    assert result.latency is None
    assert result.deadline_missed


def test_result_rejects_nonterminal_state(sample_request: Request) -> None:
    with pytest.raises(ValueError, match="requires a terminal request state"):
        RequestResult(request=sample_request, state=RequestState.QUEUED)
