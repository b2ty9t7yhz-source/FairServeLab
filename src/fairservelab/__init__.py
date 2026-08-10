"""Deterministic admission-control and fair-scheduling experiments."""

from fairservelab.contracts import (
    InvalidStateTransition,
    RejectionReason,
    Request,
    RequestResult,
    RequestState,
    can_transition,
    require_transition,
)

__version__ = "0.1.0"

__all__ = [
    "InvalidStateTransition",
    "RejectionReason",
    "Request",
    "RequestResult",
    "RequestState",
    "can_transition",
    "require_transition",
]
