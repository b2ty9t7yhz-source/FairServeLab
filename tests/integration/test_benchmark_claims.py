from pathlib import Path

import pytest

from fairservelab.benchmark import run_scenario
from fairservelab.catalog import materialize_benchmark_suite
from fairservelab.engine import SimulationRun
from fairservelab.metrics import MetricsReport, RunMetrics


def _summaries(
    entries: tuple[tuple[str, SimulationRun, MetricsReport], ...],
) -> dict[str, RunMetrics]:
    return {label: report.summary for label, _, report in entries}


def test_weighted_saturation_exposes_policy_fairness(
    tmp_path: Path,
) -> None:
    scenarios = materialize_benchmark_suite(tmp_path / "benchmarks")
    scenario = next(path for path in scenarios if path.stem == "weighted_saturation")
    entries = run_scenario(scenario, tmp_path / "weighted-results")
    summaries = _summaries(entries)

    assert {run.trace_sha256 for _, run, _ in entries} == {
        "bc96c8797f2ca3d0aa0633ff45a90cb758e9318f0e9e4621f0e09526bd376553"
    }
    assert {summary.completed_by_horizon for summary in summaries.values()} == {30}
    assert {summary.throughput_per_second for summary in summaries.values()} == {
        200_000.0
    }
    assert summaries["fifo"].jain_fairness == pytest.approx(0.490196)
    assert summaries["round_robin"].jain_fairness == pytest.approx(0.777778)
    assert summaries["drr"].jain_fairness == pytest.approx(0.991837)
    assert summaries["scfq"].jain_fairness == pytest.approx(0.997699)


def test_admission_sweep_exposes_capacity_tradeoff(tmp_path: Path) -> None:
    scenarios = materialize_benchmark_suite(tmp_path / "benchmarks")
    scenario = next(path for path in scenarios if path.stem == "admission_sweep")
    entries = run_scenario(scenario, tmp_path / "admission-results")
    summaries = _summaries(entries)

    assert summaries["fifo-k2"].rejected == 28
    assert summaries["fifo-k6"].rejected == 24
    assert summaries["fifo-k30"].rejected == 0
    assert summaries["fifo-k30"].timed_out == 14
    assert summaries["fifo-k2"].latency_p95 == 10
    assert summaries["fifo-k6"].latency_p95 == 30
    assert summaries["fifo-k30"].latency_p95 == 80
