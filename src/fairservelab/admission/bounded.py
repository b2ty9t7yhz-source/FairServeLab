"""Fixed-capacity admission control."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class AdmissionDecision(StrEnum):
    """Possible V1 admission decisions."""

    ADMIT = "admit"
    REJECT_CAPACITY = "reject_capacity"


@dataclass(frozen=True, slots=True)
class BoundedAdmission:
    """Reject arrivals when queued plus running work reaches capacity."""

    capacity: int

    def __post_init__(self) -> None:
        if isinstance(self.capacity, bool) or not isinstance(self.capacity, int):
            raise TypeError("capacity must be an integer")
        if self.capacity <= 0:
            raise ValueError("capacity must be greater than zero")

    def decide(self, *, queued: int, running: int) -> AdmissionDecision:
        """Return the decision for the current in-system counts."""

        for name, value in (("queued", queued), ("running", running)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
            if value < 0:
                raise ValueError(f"{name} must not be negative")
        if queued + running < self.capacity:
            return AdmissionDecision.ADMIT
        return AdmissionDecision.REJECT_CAPACITY
