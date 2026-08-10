"""Verified CSV, JSON, Markdown, JSONL, and plot artifacts."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402

from fairservelab import __version__
from fairservelab.engine import SimulationRun
from fairservelab.metrics import MetricsReport


def write_run_artifacts(
    output_directory: str | Path,
    run: SimulationRun,
    report: MetricsReport,
    *,
    label: str | None = None,
    scenario_sha256: str | None = None,
) -> Path:
    """Write all required artifacts for one policy replay."""

    output = Path(output_directory)
    output.mkdir(parents=True, exist_ok=True)
    run_label = label or run.policy
    payload = {
        "schema_version": 1,
        "software_version": __version__,
        "label": run_label,
        "policy": run.policy,
        "trace_sha256": run.trace_sha256,
        "cost_source": "oracle_trace_service_time",
        "time_unit": "microseconds",
        "percentile_method": "nearest_rank",
        "starvation_definition": "threshold_proxy",
        "config": run.config.to_dict(),
        **report.to_dict(),
    }
    if scenario_sha256 is not None:
        payload["scenario_sha256"] = scenario_sha256
    _write_json(output / "run.json", payload)
    _write_requests(output / "requests.csv", run)
    _write_tenants(output / "tenants.csv", report)
    _write_queue(output / "queue_timeseries.csv", run)
    _write_events(output / "events.jsonl", run)
    (output / "report.md").write_text(
        _run_markdown(run_label, run, report, scenario_sha256), encoding="utf-8"
    )
    plots = output / "plots"
    plots.mkdir(exist_ok=True)
    _plot_queue(plots / "queue_length.png", run)
    _plot_tenant_service(plots / "per_tenant_service.png", report)
    return output


def write_comparison_artifacts(
    output_directory: str | Path,
    entries: Iterable[tuple[str, SimulationRun, MetricsReport]],
    *,
    scenario_sha256: str | None = None,
) -> Path:
    """Write cross-policy tables, report, and comparison plots."""

    materialized = tuple(entries)
    if not materialized:
        raise ValueError("comparison requires at least one run")
    output = Path(output_directory)
    output.mkdir(parents=True, exist_ok=True)
    summaries = [
        {"label": label, **report.summary.to_dict()}
        for label, _, report in materialized
    ]
    _write_json(
        output / "comparison.json",
        {
            "schema_version": 1,
            "software_version": __version__,
            "trace_sha256": materialized[0][1].trace_sha256,
            **(
                {"scenario_sha256": scenario_sha256}
                if scenario_sha256 is not None
                else {}
            ),
            "runs": summaries,
        },
    )
    _write_dict_rows(output / "comparison.csv", summaries)
    (output / "comparison.md").write_text(
        _comparison_markdown(materialized, scenario_sha256), encoding="utf-8"
    )
    plots = output / "plots"
    plots.mkdir(exist_ok=True)
    _plot_latency_comparison(plots / "latency_percentiles.png", materialized)
    _plot_throughput_fairness(plots / "throughput_fairness.png", materialized)
    _plot_outcomes(plots / "outcome_counts.png", materialized)
    return output


def _write_requests(path: Path, run: SimulationRun) -> None:
    fields = [
        "request_id",
        "tenant_id",
        "arrival_time",
        "service_time",
        "priority",
        "weight",
        "deadline",
        "state",
        "admitted",
        "start_time",
        "completion_time",
        "timeout_time",
        "rejection_reason",
        "deadline_missed",
        "latency",
        "queue_delay",
    ]
    rows = []
    for result in run.results:
        request = result.request
        rows.append(
            {
                "request_id": request.request_id,
                "tenant_id": request.tenant_id,
                "arrival_time": request.arrival_time,
                "service_time": request.service_time,
                "priority": request.priority,
                "weight": request.weight,
                "deadline": request.deadline,
                "state": result.state.value,
                "admitted": result.admitted,
                "start_time": result.start_time,
                "completion_time": result.completion_time,
                "timeout_time": result.timeout_time,
                "rejection_reason": (
                    None
                    if result.rejection_reason is None
                    else result.rejection_reason.value
                ),
                "deadline_missed": result.deadline_missed,
                "latency": result.latency,
                "queue_delay": result.queue_delay,
            }
        )
    _write_dict_rows(path, rows, fields=fields)


def _write_tenants(path: Path, report: MetricsReport) -> None:
    _write_dict_rows(path, [tenant.to_dict() for tenant in report.tenants])


def _write_queue(path: Path, run: SimulationRun) -> None:
    rows = [
        {
            "time": sample.time,
            "queued": sample.queued,
            "running": sample.running,
            "in_system": sample.in_system,
        }
        for sample in run.queue_samples
    ]
    _write_dict_rows(path, rows, fields=["time", "queued", "running", "in_system"])


def _write_events(path: Path, run: SimulationRun) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for event in run.events:
            payload = {
                "event_type": event.event_type.value,
                "queued": event.queued,
                "request_id": event.request_id,
                "running": event.running,
                "state": event.state.value,
                "tenant_id": event.tenant_id,
                "time": event.time,
            }
            stream.write(json.dumps(payload, sort_keys=True) + "\n")


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _write_dict_rows(
    path: Path,
    rows: list[dict[str, Any]],
    *,
    fields: list[str] | None = None,
) -> None:
    if not rows and fields is None:
        raise ValueError(f"Cannot infer CSV fields for empty output: {path}")
    fieldnames = fields or list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _run_markdown(
    label: str,
    run: SimulationRun,
    report: MetricsReport,
    scenario_sha256: str | None,
) -> str:
    summary = report.summary
    fairness = (
        "undefined" if summary.jain_fairness is None else f"{summary.jain_fairness:.6f}"
    )
    return f"""# FairServeLab Run Report: {label}

This report describes a deterministic simulation. It is not a production
performance measurement.

## Provenance

- Policy: `{run.policy}`
- FairServeLab version: `{__version__}`
- Trace SHA-256: `{run.trace_sha256}`
{f"- Scenario SHA-256: `{scenario_sha256}`" if scenario_sha256 is not None else ""}
- Time unit: microseconds
- Cost source: `oracle_trace_service_time`
- Percentile method: `nearest_rank`

## Summary

| Metric | Value |
| --- | ---: |
| Arrivals | {summary.arrivals} |
| Accepted | {summary.accepted} |
| Rejected | {summary.rejected} |
| Completed by horizon | {summary.completed_by_horizon} |
| Timed out | {summary.timed_out} |
| Throughput (requests/simulated second) | {summary.throughput_per_second:.6f} |
| Latency p50 | {_display(summary.latency_p50)} |
| Latency p95 | {_display(summary.latency_p95)} |
| Latency p99 | {_display(summary.latency_p99)} |
| Deadline misses | {summary.deadline_misses}/{summary.deadline_requests} |
| Jain weighted fairness | {fairness} |
| Starvation proxy count | {summary.starvation_count} |
| Average queue length | {summary.average_queue_length:.6f} |
| Maximum queue length | {summary.maximum_queue_length} |

## Limitations

- Service times are known from the offline trace.
- Logical-time throughput is not wall-clock server throughput.
- The starvation metric is a configured threshold proxy.
- Jain fairness is descriptive when tenants do not have comparable demand.
"""


def _comparison_markdown(
    entries: tuple[tuple[str, SimulationRun, MetricsReport], ...],
    scenario_sha256: str | None,
) -> str:
    lines = [
        "# FairServeLab Policy Comparison",
        "",
        "All rows replay the same trace. Values are simulated, "
        "not production measurements.",
        "",
        f"- FairServeLab version: `{__version__}`",
        f"- Trace SHA-256: `{entries[0][1].trace_sha256}`",
    ]
    if scenario_sha256 is not None:
        lines.append(f"- Scenario SHA-256: `{scenario_sha256}`")
    lines.extend(
        [
            "",
            "| Label | Throughput | p95 latency | Rejected | Timed out | "
            "Jain fairness |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, _, report in entries:
        summary = report.summary
        fairness = (
            "undefined"
            if summary.jain_fairness is None
            else f"{summary.jain_fairness:.6f}"
        )
        lines.append(
            f"| {label} | {summary.throughput_per_second:.6f} | "
            f"{_display(summary.latency_p95)} | {summary.rejected} | "
            f"{summary.timed_out} | {fairness} |"
        )
    lines.extend(
        [
            "",
            "Do not interpret one metric as an overall winner; inspect the full "
            "outcome and tenant tables.",
            "",
        ]
    )
    return "\n".join(lines)


def _plot_queue(path: Path, run: SimulationRun) -> None:
    times = [sample.time for sample in run.queue_samples]
    queued = [sample.queued for sample in run.queue_samples]
    figure, axis = plt.subplots(figsize=(8, 4.5))
    axis.step(times, queued, where="post")
    axis.axvline(run.config.horizon, color="black", linestyle="--", label="horizon")
    axis.set(
        title=f"Queue length — {run.policy}",
        xlabel="Logical time (µs)",
        ylabel="Queued requests",
    )
    axis.legend()
    figure.tight_layout()
    figure.savefig(path, dpi=140, metadata={"Software": "FairServeLab"})
    plt.close(figure)


def _plot_tenant_service(path: Path, report: MetricsReport) -> None:
    labels = [tenant.tenant_id for tenant in report.tenants]
    values = [tenant.normalized_service for tenant in report.tenants]
    figure, axis = plt.subplots(figsize=(8, 4.5))
    axis.bar(labels, values)
    axis.set(title="Weight-normalized delivered service", ylabel="Service / weight")
    axis.tick_params(axis="x", rotation=30)
    figure.tight_layout()
    figure.savefig(path, dpi=140, metadata={"Software": "FairServeLab"})
    plt.close(figure)


def _plot_latency_comparison(
    path: Path, entries: tuple[tuple[str, SimulationRun, MetricsReport], ...]
) -> None:
    labels = [entry[0] for entry in entries]
    p50 = [entry[2].summary.latency_p50 or 0 for entry in entries]
    p95 = [entry[2].summary.latency_p95 or 0 for entry in entries]
    p99 = [entry[2].summary.latency_p99 or 0 for entry in entries]
    positions = range(len(labels))
    figure, axis = plt.subplots(figsize=(9, 5))
    width = 0.25
    axis.bar([x - width for x in positions], p50, width, label="p50")
    axis.bar(list(positions), p95, width, label="p95")
    axis.bar([x + width for x in positions], p99, width, label="p99")
    axis.set_xticks(list(positions), labels, rotation=30, ha="right")
    axis.set(title="Latency percentiles", ylabel="Logical microseconds")
    axis.legend()
    figure.tight_layout()
    figure.savefig(path, dpi=140, metadata={"Software": "FairServeLab"})
    plt.close(figure)


def _plot_throughput_fairness(
    path: Path, entries: tuple[tuple[str, SimulationRun, MetricsReport], ...]
) -> None:
    labels = [entry[0] for entry in entries]
    throughput = [entry[2].summary.throughput_per_second for entry in entries]
    fairness = [entry[2].summary.jain_fairness for entry in entries]
    positions = list(range(len(labels)))
    figure, (throughput_axis, fairness_axis) = plt.subplots(1, 2, figsize=(11, 4.8))
    throughput_axis.bar(positions, throughput)
    throughput_axis.set(
        title="Throughput",
        ylabel="Requests / simulated second",
    )
    fairness_axis.bar(
        positions,
        [value if value is not None else 0 for value in fairness],
    )
    fairness_axis.set(
        title="Weight-normalized Jain fairness",
        ylabel="Index",
        ylim=(0, 1.05),
    )
    for axis in (throughput_axis, fairness_axis):
        axis.set_xticks(positions, labels, rotation=30, ha="right")
    for position, value in zip(positions, fairness, strict=True):
        if value is None:
            fairness_axis.text(position, 0.02, "undefined", rotation=90)
    figure.suptitle("Throughput and fairness by policy")
    figure.tight_layout()
    figure.savefig(path, dpi=140, metadata={"Software": "FairServeLab"})
    plt.close(figure)


def _plot_outcomes(
    path: Path, entries: tuple[tuple[str, SimulationRun, MetricsReport], ...]
) -> None:
    labels = [entry[0] for entry in entries]
    completed = [entry[2].summary.completed_total for entry in entries]
    rejected = [entry[2].summary.rejected for entry in entries]
    timed_out = [entry[2].summary.timed_out for entry in entries]
    figure, axis = plt.subplots(figsize=(9, 5))
    axis.bar(labels, completed, label="completed")
    axis.bar(labels, rejected, bottom=completed, label="rejected")
    bottoms = [a + b for a, b in zip(completed, rejected, strict=True)]
    axis.bar(labels, timed_out, bottom=bottoms, label="timed out")
    axis.set(title="Terminal outcomes", ylabel="Requests")
    axis.tick_params(axis="x", rotation=30)
    axis.legend()
    figure.tight_layout()
    figure.savefig(path, dpi=140, metadata={"Software": "FairServeLab"})
    plt.close(figure)


def _display(value: Any | None) -> str:
    return "undefined" if value is None else str(value)
