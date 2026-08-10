"""Validated simulation configuration."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class SchedulerName(StrEnum):
    """Scheduler implementations supported by V1."""

    FIFO = "fifo"
    STRICT_PRIORITY = "strict_priority"
    ROUND_ROBIN = "round_robin"
    DRR = "drr"
    SCFQ = "scfq"


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    """Policy-independent controls for one deterministic simulation."""

    workers: int
    capacity: int
    horizon: int
    queue_timeout: int | None = None
    starvation_threshold: int = 1_000_000
    drr_quantum: int = 1_000

    def __post_init__(self) -> None:
        _positive_integer("workers", self.workers)
        _positive_integer("capacity", self.capacity)
        if self.capacity < self.workers:
            raise ValueError("capacity must be at least workers")
        _positive_integer("horizon", self.horizon)
        _positive_integer("starvation_threshold", self.starvation_threshold)
        _positive_integer("drr_quantum", self.drr_quantum)
        if self.queue_timeout is not None:
            _positive_integer("queue_timeout", self.queue_timeout)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable configuration dictionary."""

        return asdict(self)


def _positive_integer(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
