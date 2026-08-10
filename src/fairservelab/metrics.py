"""Explicit, deterministic metrics for completed simulation runs."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from statistics import fmean
from typing import Any

from fairservelab.contracts import RequestResult, RequestState
from fairservelab.engine import QueueSample, ServiceInterval, SimulationRun


@dataclass(frozen=True, slots=True)
class TenantMetrics:
    """Per-tenant metrics under one policy replay."""

    tenant_id: str
    weight: int
    arrivals: int
    accepted: int
    rejected: int
    completed_by_horizon: int
    completed_total: int
    timed_out: int
    throughput_per_second: float
    delivered_service: int
    normalized_service: float
    slowdown_mean: float | None
    slowdown_p95: float | None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary."""

        return asdict(self)


@dataclass(frozen=True, slots=True)
class RunMetrics:
    """Aggregate metrics for one policy replay."""

    policy: str
    arrivals: int
    accepted: int
    rejected: int
    completed_by_horizon: int
    completed_total: int
    timed_out: int
    acceptance_rate: float
    rejection_rate: float
    timeout_rate: float
    throughput_per_second: float
    latency_p50: int | None
    latency_p95: int | None
    latency_p99: int | None
    queue_delay_p50: int | None
    queue_delay_p95: int | None
    queue_delay_p99: int | None
    deadline_requests: int
    deadline_misses: int
    deadline_miss_rate: float
    starvation_count: int
    jain_fairness: float | None
    average_queue_length: float
    maximum_queue_length: int
    drain_completion_time: int

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary."""

        return asdict(self)


@dataclass(frozen=True, slots=True)
class MetricsReport:
    """Aggregate and per-tenant metrics for one simulation."""

    summary: RunMetrics
    tenants: tuple[TenantMetrics, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a stable JSON-ready representation."""

        return {
            "summary": self.summary.to_dict(),
            "tenants": [tenant.to_dict() for tenant in self.tenants],
        }


def calculate_metrics(run: SimulationRun) -> MetricsReport:
    """Calculate V1 metrics using the run's fixed observation horizon."""

    results = run.results
    horizon = run.config.horizon
    arrivals = len(results)
    accepted = sum(result.admitted for result in results)
    rejected = sum(result.state is RequestState.REJECTED for result in results)
    timed_out = sum(result.state is RequestState.TIMED_OUT for result in results)
    completed = tuple(
        result for result in results if result.state is RequestState.COMPLETED
    )
    completed_by_horizon = sum(
        result.completion_time is not None and result.completion_time <= horizon
        for result in completed
    )

    latencies = [result.latency for result in completed if result.latency is not None]
    queue_delays = [
        result.queue_delay for result in completed if result.queue_delay is not None
    ]
    deadline_results = [
        result
        for result in results
        if result.admitted and result.request.deadline is not None
    ]
    deadline_misses = sum(result.deadline_missed for result in deadline_results)
    starvation_count = sum(
        _waiting_time(result) >= run.config.starvation_threshold
        for result in results
        if result.admitted
    )
    delivered = _delivered_service(run.service_intervals, horizon)
    weights = {result.request.tenant_id: result.request.weight for result in results}
    fairness = _jain_fairness(delivered, weights)
    tenant_metrics = _tenant_metrics(results, delivered, horizon)

    summary = RunMetrics(
        policy=run.policy,
        arrivals=arrivals,
        accepted=accepted,
        rejected=rejected,
        completed_by_horizon=completed_by_horizon,
        completed_total=len(completed),
        timed_out=timed_out,
        acceptance_rate=_ratio(accepted, arrivals),
        rejection_rate=_ratio(rejected, arrivals),
        timeout_rate=_ratio(timed_out, accepted),
        throughput_per_second=completed_by_horizon * 1_000_000 / horizon,
        latency_p50=_nearest_rank(latencies, 0.50),
        latency_p95=_nearest_rank(latencies, 0.95),
        latency_p99=_nearest_rank(latencies, 0.99),
        queue_delay_p50=_nearest_rank(queue_delays, 0.50),
        queue_delay_p95=_nearest_rank(queue_delays, 0.95),
        queue_delay_p99=_nearest_rank(queue_delays, 0.99),
        deadline_requests=len(deadline_results),
        deadline_misses=deadline_misses,
        deadline_miss_rate=_ratio(deadline_misses, len(deadline_results)),
        starvation_count=starvation_count,
        jain_fairness=fairness,
        average_queue_length=_average_queue_length(run.queue_samples, horizon),
        maximum_queue_length=max(
            (sample.queued for sample in run.queue_samples if sample.time <= horizon),
            default=0,
        ),
        drain_completion_time=max(result.terminal_time for result in results),
    )
    return MetricsReport(summary=summary, tenants=tenant_metrics)


def _tenant_metrics(
    results: tuple[RequestResult, ...],
    delivered: dict[str, int],
    horizon: int,
) -> tuple[TenantMetrics, ...]:
    grouped: dict[str, list[RequestResult]] = {}
    for result in results:
        grouped.setdefault(result.request.tenant_id, []).append(result)

    metrics = []
    for tenant_id in sorted(grouped):
        tenant_results = grouped[tenant_id]
        weight = tenant_results[0].request.weight
        accepted = sum(result.admitted for result in tenant_results)
        rejected = sum(
            result.state is RequestState.REJECTED for result in tenant_results
        )
        completed = [
            result
            for result in tenant_results
            if result.state is RequestState.COMPLETED
        ]
        completed_by_horizon = sum(
            result.completion_time is not None and result.completion_time <= horizon
            for result in completed
        )
        timed_out = sum(
            result.state is RequestState.TIMED_OUT for result in tenant_results
        )
        slowdowns = [
            result.latency / result.request.service_time
            for result in completed
            if result.latency is not None
        ]
        service = delivered.get(tenant_id, 0)
        metrics.append(
            TenantMetrics(
                tenant_id=tenant_id,
                weight=weight,
                arrivals=len(tenant_results),
                accepted=accepted,
                rejected=rejected,
                completed_by_horizon=completed_by_horizon,
                completed_total=len(completed),
                timed_out=timed_out,
                throughput_per_second=completed_by_horizon * 1_000_000 / horizon,
                delivered_service=service,
                normalized_service=service / weight,
                slowdown_mean=fmean(slowdowns) if slowdowns else None,
                slowdown_p95=_nearest_rank(slowdowns, 0.95),
            )
        )
    return tuple(metrics)


def _delivered_service(
    intervals: tuple[ServiceInterval, ...], horizon: int
) -> dict[str, int]:
    delivered: dict[str, int] = {}
    for interval in intervals:
        overlap = max(0, min(interval.end, horizon) - max(interval.start, 0))
        delivered[interval.tenant_id] = delivered.get(interval.tenant_id, 0) + overlap
    return delivered


def _jain_fairness(delivered: dict[str, int], weights: dict[str, int]) -> float | None:
    normalized = [
        delivered.get(tenant_id, 0) / weight
        for tenant_id, weight in sorted(weights.items())
    ]
    if not normalized or sum(normalized) == 0:
        return None
    return sum(normalized) ** 2 / (len(normalized) * sum(x * x for x in normalized))


def _waiting_time(result: RequestResult) -> int:
    if result.state is RequestState.COMPLETED:
        assert result.queue_delay is not None
        return result.queue_delay
    if result.state is RequestState.TIMED_OUT:
        assert result.timeout_time is not None
        return result.timeout_time - result.request.arrival_time
    return 0


def _nearest_rank(values: Iterable[int | float], percentile: float) -> Any | None:
    ordered = sorted(values)
    if not ordered:
        return None
    rank = max(1, math.ceil(percentile * len(ordered)))
    return ordered[rank - 1]


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def _average_queue_length(samples: tuple[QueueSample, ...], horizon: int) -> float:
    area = 0
    for index, sample in enumerate(samples):
        if sample.time >= horizon:
            break
        next_time = samples[index + 1].time if index + 1 < len(samples) else horizon
        end = min(next_time, horizon)
        if end > sample.time:
            area += sample.queued * (end - sample.time)
    return area / horizon
