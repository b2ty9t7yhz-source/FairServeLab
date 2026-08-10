"""Deterministic scheduler implementations."""

from __future__ import annotations

from fairservelab.config import SchedulerName
from fairservelab.schedulers.base import Scheduler, SchedulerError
from fairservelab.schedulers.drr import DeficitRoundRobinScheduler
from fairservelab.schedulers.fifo import FifoScheduler
from fairservelab.schedulers.round_robin import RoundRobinScheduler
from fairservelab.schedulers.scfq import SelfClockedFairQueueScheduler
from fairservelab.schedulers.strict_priority import StrictPriorityScheduler


def create_scheduler(
    name: SchedulerName | str, *, drr_quantum: int = 1_000
) -> Scheduler:
    """Construct a supported scheduler by stable public name."""

    try:
        scheduler_name = SchedulerName(name)
    except ValueError as error:
        choices = ", ".join(item.value for item in SchedulerName)
        raise ValueError(
            f"Unknown scheduler {name!r}; choose one of: {choices}"
        ) from error

    if scheduler_name is SchedulerName.FIFO:
        return FifoScheduler()
    if scheduler_name is SchedulerName.STRICT_PRIORITY:
        return StrictPriorityScheduler()
    if scheduler_name is SchedulerName.ROUND_ROBIN:
        return RoundRobinScheduler()
    if scheduler_name is SchedulerName.DRR:
        return DeficitRoundRobinScheduler(quantum=drr_quantum)
    return SelfClockedFairQueueScheduler()


__all__ = [
    "DeficitRoundRobinScheduler",
    "FifoScheduler",
    "RoundRobinScheduler",
    "Scheduler",
    "SchedulerError",
    "SelfClockedFairQueueScheduler",
    "StrictPriorityScheduler",
    "create_scheduler",
]
