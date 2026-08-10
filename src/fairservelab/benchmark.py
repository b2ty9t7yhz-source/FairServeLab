"""Scenario loading and reproducible multi-policy benchmark execution."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fairservelab.artifacts import (
    write_comparison_artifacts,
    write_run_artifacts,
)
from fairservelab.config import SchedulerName, SimulationConfig
from fairservelab.engine import SimulationRun, simulate
from fairservelab.metrics import MetricsReport, calculate_metrics
from fairservelab.schedulers import create_scheduler
from fairservelab.traces import TraceValidationError, load_trace


@dataclass(frozen=True, slots=True)
class BenchmarkRunSpec:
    """One labeled scheduler/configuration replay in a scenario."""

    label: str
    scheduler: SchedulerName
    simulation_overrides: dict[str, Any]


@dataclass(frozen=True, slots=True)
class BenchmarkScenario:
    """A validated trace, base configuration, and comparison run list."""

    name: str
    description: str
    trace_path: Path
    simulation: dict[str, Any]
    runs: tuple[BenchmarkRunSpec, ...]


def load_scenario(path: str | Path) -> BenchmarkScenario:
    """Load a versioned JSON benchmark scenario."""

    scenario_path = Path(path)
    try:
        payload = json.loads(scenario_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise TraceValidationError(
            f"Cannot load scenario {scenario_path}: {error}"
        ) from error
    if payload.get("schema_version") != 1:
        raise ValueError("scenario schema_version must be 1")
    for field in ("name", "description", "trace", "simulation", "runs"):
        if field not in payload:
            raise ValueError(f"scenario is missing {field}")
    if not isinstance(payload["runs"], list) or not payload["runs"]:
        raise ValueError("scenario runs must be a nonempty list")

    runs = []
    labels: set[str] = set()
    for index, item in enumerate(payload["runs"]):
        if not isinstance(item, dict):
            raise TypeError(f"scenario run {index} must be an object")
        try:
            label = item["label"]
            scheduler = SchedulerName(item["scheduler"])
        except KeyError as error:
            raise ValueError(
                f"scenario run {index} is missing {error.args[0]}"
            ) from error
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"scenario run {index} has an invalid label")
        if label in labels:
            raise ValueError(f"duplicate scenario run label: {label}")
        labels.add(label)
        overrides = item.get("simulation_overrides", {})
        if not isinstance(overrides, dict):
            raise TypeError("simulation_overrides must be an object")
        runs.append(
            BenchmarkRunSpec(
                label=label,
                scheduler=scheduler,
                simulation_overrides=overrides,
            )
        )

    trace_path = (scenario_path.parent / payload["trace"]).resolve()
    return BenchmarkScenario(
        name=payload["name"],
        description=payload["description"],
        trace_path=trace_path,
        simulation=payload["simulation"],
        runs=tuple(runs),
    )


def run_scenario(
    scenario_path: str | Path, output_directory: str | Path
) -> tuple[tuple[str, SimulationRun, MetricsReport], ...]:
    """Replay every labeled run and write complete comparison artifacts."""

    scenario = load_scenario(scenario_path)
    trace = load_trace(scenario.trace_path)
    entries = []
    output = Path(output_directory)
    for run_spec in scenario.runs:
        config_values = dict(scenario.simulation)
        config_values.update(run_spec.simulation_overrides)
        config = SimulationConfig(**config_values)
        scheduler = create_scheduler(run_spec.scheduler, drr_quantum=config.drr_quantum)
        run = simulate(
            trace.requests,
            config=config,
            scheduler=scheduler,
            source_trace_sha256=trace.sha256,
        )
        report = calculate_metrics(run)
        write_run_artifacts(
            output / "runs" / run_spec.label,
            run,
            report,
            label=run_spec.label,
        )
        entries.append((run_spec.label, run, report))
    materialized = tuple(entries)
    write_comparison_artifacts(output, materialized)
    return materialized
