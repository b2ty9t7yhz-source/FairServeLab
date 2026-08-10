"""Fixed-seed synthetic workload generation."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from typing import Any

from fairservelab.contracts import Request
from fairservelab.traces import validate_requests


@dataclass(frozen=True, slots=True)
class SyntheticTraceConfig:
    """Inputs for the deterministic general-purpose trace generator."""

    request_count: int
    tenant_count: int
    seed: int
    horizon: int
    minimum_service_time: int = 1_000
    maximum_service_time: int = 20_000
    maximum_priority: int = 3
    deadline_probability: float = 0.25
    maximum_deadline_slack: int = 50_000

    def __post_init__(self) -> None:
        for name in (
            "request_count",
            "tenant_count",
            "horizon",
            "minimum_service_time",
            "maximum_service_time",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
            if value <= 0:
                raise ValueError(f"{name} must be greater than zero")
        if self.minimum_service_time > self.maximum_service_time:
            raise ValueError("minimum_service_time cannot exceed maximum_service_time")
        if self.maximum_priority < 0:
            raise ValueError("maximum_priority must not be negative")
        if not 0.0 <= self.deadline_probability <= 1.0:
            raise ValueError("deadline_probability must be between zero and one")
        if self.maximum_deadline_slack < 0:
            raise ValueError("maximum_deadline_slack must not be negative")

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-ready generator inputs."""

        return asdict(self)


def generate_trace(config: SyntheticTraceConfig) -> tuple[Request, ...]:
    """Generate an identical trace for identical config and Python version."""

    random_source = random.Random(config.seed)
    tenant_ids = [f"tenant-{index + 1:02d}" for index in range(config.tenant_count)]
    weights = {tenant: 1 + (index % 4) for index, tenant in enumerate(tenant_ids)}
    requests = []
    for index in range(config.request_count):
        tenant_id = random_source.choice(tenant_ids)
        arrival_time = random_source.randint(0, config.horizon)
        service_time = random_source.randint(
            config.minimum_service_time, config.maximum_service_time
        )
        deadline = None
        if random_source.random() < config.deadline_probability:
            deadline = (
                arrival_time
                + service_time
                + random_source.randint(0, config.maximum_deadline_slack)
            )
        requests.append(
            Request(
                request_id=f"request-{index + 1:06d}",
                tenant_id=tenant_id,
                arrival_time=arrival_time,
                service_time=service_time,
                priority=random_source.randint(0, config.maximum_priority),
                weight=weights[tenant_id],
                deadline=deadline,
            )
        )
    return validate_requests(requests)
