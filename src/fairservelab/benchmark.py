"""Scenario loading and reproducible multi-policy benchmark execution."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fairservelab import __version__
from fairservelab.artifacts import (
    write_comparison_artifacts,
    write_run_artifacts,
)
from fairservelab.config import SchedulerName, SimulationConfig
from fairservelab.engine import SimulationRun, simulate
from fairservelab.metrics import MetricsReport, calculate_metrics
from fairservelab.schedulers import create_scheduler
from fairservelab.traces import TraceData, TraceValidationError, load_trace

_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class BenchmarkRunSpec:
    """One labeled scheduler/configuration replay in a scenario."""

    label: str
    scheduler: SchedulerName
    simulation_overrides: dict[str, Any]


@dataclass(frozen=True, slots=True)
class BenchmarkScenario:
    """A validated trace, base configuration, and comparison run list."""

    schema_version: int
    name: str
    description: str
    trace_path: Path
    expected_trace_sha256: str | None
    simulation: dict[str, Any]
    runs: tuple[BenchmarkRunSpec, ...]


@dataclass(frozen=True, slots=True)
class BenchmarkSuiteEntry:
    """Provenance and output summary for one completed scenario."""

    name: str
    schema_version: int
    description: str
    scenario_sha256: str
    trace_sha256: str
    run_count: int
    output: str

    def to_dict(self) -> dict[str, str | int]:
        """Return a stable JSON-ready representation."""

        return {
            "name": self.name,
            "schema_version": self.schema_version,
            "description": self.description,
            "scenario_sha256": self.scenario_sha256,
            "trace_sha256": self.trace_sha256,
            "run_count": self.run_count,
            "output": self.output,
        }


@dataclass(frozen=True, slots=True)
class ScenarioValidation:
    """Structured preflight result for one scenario and its trace."""

    name: str
    schema_version: int
    software_version: str
    scenario_sha256: str
    trace_sha256: str
    trace_digest_pinned: bool
    request_count: int
    tenant_count: int
    run_count: int

    def to_dict(self) -> dict[str, str | int | bool]:
        """Return a stable JSON-ready representation."""

        return {
            "name": self.name,
            "schema_version": self.schema_version,
            "software_version": self.software_version,
            "scenario_sha256": self.scenario_sha256,
            "trace_sha256": self.trace_sha256,
            "trace_digest_pinned": self.trace_digest_pinned,
            "request_count": self.request_count,
            "tenant_count": self.tenant_count,
            "run_count": self.run_count,
        }


def load_scenario(path: str | Path) -> BenchmarkScenario:
    """Load a versioned JSON benchmark scenario."""

    scenario_path = Path(path)
    try:
        payload = json.loads(scenario_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise TraceValidationError(
            f"Cannot load scenario {scenario_path}: {error}"
        ) from error
    if not isinstance(payload, dict):
        raise TypeError("scenario root must be an object")
    schema_version = payload.get("schema_version")
    if (
        isinstance(schema_version, bool)
        or not isinstance(schema_version, int)
        or schema_version not in (1, 2)
    ):
        raise ValueError("scenario schema_version must be 1 or 2")
    for field in ("name", "description", "trace", "simulation", "runs"):
        if field not in payload:
            raise ValueError(f"scenario is missing {field}")
    name = payload["name"]
    if not isinstance(name, str) or re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name) is None:
        raise ValueError("scenario name must be a lowercase slug")
    description = payload["description"]
    if not isinstance(description, str) or not description.strip():
        raise ValueError("scenario description must be a nonempty string")
    trace = payload["trace"]
    if not isinstance(trace, str) or not trace.strip():
        raise ValueError("scenario trace must be a nonempty path string")
    expected_trace_sha256 = payload.get("trace_sha256")
    if schema_version == 2 and expected_trace_sha256 is None:
        raise ValueError("scenario schema v2 requires trace_sha256")
    if expected_trace_sha256 is not None and (
        not isinstance(expected_trace_sha256, str)
        or _SHA256_PATTERN.fullmatch(expected_trace_sha256) is None
    ):
        raise ValueError("scenario trace_sha256 must be 64 lowercase hex characters")
    simulation = payload["simulation"]
    if not isinstance(simulation, dict):
        raise TypeError("scenario simulation must be an object")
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

    trace_path = (scenario_path.parent / trace).resolve()
    return BenchmarkScenario(
        schema_version=schema_version,
        name=name,
        description=description,
        trace_path=trace_path,
        expected_trace_sha256=expected_trace_sha256,
        simulation=simulation,
        runs=tuple(runs),
    )


def validate_scenario(path: str | Path) -> ScenarioValidation:
    """Validate scenario controls, configuration, trace, and pinned digest."""

    scenario_path = Path(path)
    scenario = load_scenario(scenario_path)
    trace = load_trace(scenario.trace_path)
    _require_expected_trace_digest(scenario, trace)
    for run_spec in scenario.runs:
        values = dict(scenario.simulation)
        values.update(run_spec.simulation_overrides)
        SimulationConfig(**values)
    return ScenarioValidation(
        name=scenario.name,
        schema_version=scenario.schema_version,
        software_version=__version__,
        scenario_sha256=hashlib.sha256(scenario_path.read_bytes()).hexdigest(),
        trace_sha256=trace.sha256,
        trace_digest_pinned=scenario.expected_trace_sha256 is not None,
        request_count=len(trace.requests),
        tenant_count=len({request.tenant_id for request in trace.requests}),
        run_count=len(scenario.runs),
    )


def run_scenario(
    scenario_path: str | Path, output_directory: str | Path
) -> tuple[tuple[str, SimulationRun, MetricsReport], ...]:
    """Replay every labeled run and write complete comparison artifacts."""

    scenario = load_scenario(scenario_path)
    trace = load_trace(scenario.trace_path)
    _require_expected_trace_digest(scenario, trace)
    scenario_sha256 = hashlib.sha256(Path(scenario_path).read_bytes()).hexdigest()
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
            scenario_sha256=scenario_sha256,
        )
        entries.append((run_spec.label, run, report))
    materialized = tuple(entries)
    write_comparison_artifacts(output, materialized, scenario_sha256=scenario_sha256)
    return materialized


def run_benchmark_suite(
    benchmark_root: str | Path, output_directory: str | Path
) -> tuple[BenchmarkSuiteEntry, ...]:
    """Run every sorted scenario and write a provenance-rich suite index."""

    root = Path(benchmark_root)
    scenario_paths = tuple(sorted((root / "scenarios").glob("*.json")))
    if not scenario_paths:
        raise ValueError(f"no scenario JSON files found under {root / 'scenarios'}")

    output = Path(output_directory)
    suite_entries: list[BenchmarkSuiteEntry] = []
    names: set[str] = set()
    for scenario_path in scenario_paths:
        scenario = load_scenario(scenario_path)
        if scenario.name in names:
            raise ValueError(f"duplicate scenario name: {scenario.name}")
        names.add(scenario.name)
        runs = run_scenario(scenario_path, output / scenario.name)
        suite_entries.append(
            BenchmarkSuiteEntry(
                name=scenario.name,
                schema_version=scenario.schema_version,
                description=scenario.description,
                scenario_sha256=hashlib.sha256(scenario_path.read_bytes()).hexdigest(),
                trace_sha256=runs[0][1].trace_sha256,
                run_count=len(runs),
                output=scenario.name,
            )
        )

    materialized = tuple(suite_entries)
    _write_suite_index(output, materialized)
    return materialized


def _write_suite_index(output: Path, entries: tuple[BenchmarkSuiteEntry, ...]) -> None:
    output.mkdir(parents=True, exist_ok=True)
    run_count = sum(entry.run_count for entry in entries)
    payload = {
        "schema_version": 1,
        "software_version": __version__,
        "scenario_count": len(entries),
        "run_count": run_count,
        "scenarios": [entry.to_dict() for entry in entries],
    }
    (output / "suite.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# FairServeLab Benchmark Suite",
        "",
        "All results use deterministic synthetic traces and simulated logical time.",
        "They are not production performance measurements.",
        "",
        f"- Scenarios: {len(entries)}",
        f"- Policy replays: {run_count}",
        "",
        "| Scenario | Runs | Trace SHA-256 | Output |",
        "| --- | ---: | --- | --- |",
    ]
    lines.extend(
        f"| {entry.name} | {entry.run_count} | `{entry.trace_sha256}` | "
        f"`{entry.output}/` |"
        for entry in entries
    )
    lines.append("")
    (output / "suite.md").write_text("\n".join(lines), encoding="utf-8")


def _require_expected_trace_digest(
    scenario: BenchmarkScenario, trace: TraceData
) -> None:
    expected = scenario.expected_trace_sha256
    if expected is not None and trace.sha256 != expected:
        raise TraceValidationError(
            f"Trace SHA-256 mismatch: expected {expected}, observed {trace.sha256}"
        )
