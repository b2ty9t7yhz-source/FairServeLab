"""Command-line interface for trace generation and deterministic replay."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

from fairservelab import __version__
from fairservelab.artifacts import write_run_artifacts
from fairservelab.benchmark import (
    run_benchmark_suite,
    run_scenario,
    validate_scenario,
)
from fairservelab.catalog import materialize_benchmark_suite
from fairservelab.config import SchedulerName, SimulationConfig
from fairservelab.engine import simulate
from fairservelab.generator import SyntheticTraceConfig, generate_trace
from fairservelab.metrics import calculate_metrics
from fairservelab.schedulers import create_scheduler
from fairservelab.traces import load_trace, write_trace


def main(argv: Sequence[str] | None = None) -> int:
    """Run the FairServeLab command-line interface."""

    parser = _parser()
    arguments = parser.parse_args(argv)
    try:
        handler = cast(Callable[[argparse.Namespace], int], arguments.handler)
        return handler(arguments)
    except (OSError, TypeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fairservelab",
        description="Deterministic admission-control and scheduling experiments.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_trace = subparsers.add_parser(
        "validate-trace", help="validate a trace without running a simulation"
    )
    validate_trace.add_argument("--trace", type=Path, required=True)
    validate_trace.set_defaults(handler=_validate_trace)

    validate_scenario_parser = subparsers.add_parser(
        "validate-scenario", help="validate scenario controls and pinned trace"
    )
    validate_scenario_parser.add_argument("--scenario", type=Path, required=True)
    validate_scenario_parser.set_defaults(handler=_validate_scenario)

    generate = subparsers.add_parser("generate", help="generate a fixed-seed trace")
    generate.add_argument("--output", type=Path, required=True)
    generate.add_argument("--requests", type=int, required=True)
    generate.add_argument("--tenants", type=int, required=True)
    generate.add_argument("--seed", type=int, required=True)
    generate.add_argument("--horizon", type=int, required=True)
    generate.add_argument("--minimum-service-time", type=int, default=1_000)
    generate.add_argument("--maximum-service-time", type=int, default=20_000)
    generate.set_defaults(handler=_generate)

    run = subparsers.add_parser("run", help="run one scheduler on one trace")
    run.add_argument("--trace", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument(
        "--scheduler", choices=[item.value for item in SchedulerName], required=True
    )
    _simulation_arguments(run)
    run.set_defaults(handler=_run)

    benchmark = subparsers.add_parser(
        "benchmark", help="run every policy in a scenario JSON"
    )
    benchmark.add_argument("--scenario", type=Path, required=True)
    benchmark.add_argument("--output", type=Path, required=True)
    benchmark.set_defaults(handler=_benchmark)

    benchmark_suite = subparsers.add_parser(
        "benchmark-suite", help="run every scenario in a benchmark catalog"
    )
    benchmark_suite.add_argument("--root", type=Path, required=True)
    benchmark_suite.add_argument("--output", type=Path, required=True)
    benchmark_suite.set_defaults(handler=_benchmark_suite)

    suite = subparsers.add_parser(
        "materialize-suite", help="write the built-in synthetic benchmark catalog"
    )
    suite.add_argument("--root", type=Path, required=True)
    suite.set_defaults(handler=_materialize_suite)
    return parser


def _simulation_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--capacity", type=int, required=True)
    parser.add_argument("--horizon", type=int, required=True)
    parser.add_argument("--queue-timeout", type=int)
    parser.add_argument("--starvation-threshold", type=int, default=1_000_000)
    parser.add_argument("--drr-quantum", type=int, default=1_000)


def _generate(arguments: argparse.Namespace) -> int:
    config = SyntheticTraceConfig(
        request_count=arguments.requests,
        tenant_count=arguments.tenants,
        seed=arguments.seed,
        horizon=arguments.horizon,
        minimum_service_time=arguments.minimum_service_time,
        maximum_service_time=arguments.maximum_service_time,
    )
    requests = generate_trace(config)
    digest = write_trace(arguments.output, requests)
    manifest = arguments.output.with_suffix(".manifest.json")
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "software_version": __version__,
                "generator": config.to_dict(),
                "trace_sha256": digest,
                "contains_patient_data": False,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps({"trace": str(arguments.output), "sha256": digest}, sort_keys=True)
    )
    return 0


def _validate_trace(arguments: argparse.Namespace) -> int:
    trace = load_trace(arguments.trace)
    requests = trace.requests
    print(
        json.dumps(
            {
                "first_arrival": requests[0].arrival_time,
                "last_arrival": requests[-1].arrival_time,
                "request_count": len(requests),
                "schema_version": 1,
                "software_version": __version__,
                "tenant_count": len({request.tenant_id for request in requests}),
                "total_service_time": sum(request.service_time for request in requests),
                "trace_sha256": trace.sha256,
            },
            sort_keys=True,
        )
    )
    return 0


def _validate_scenario(arguments: argparse.Namespace) -> int:
    validation = validate_scenario(arguments.scenario)
    print(json.dumps(validation.to_dict(), sort_keys=True))
    return 0


def _run(arguments: argparse.Namespace) -> int:
    trace = load_trace(arguments.trace)
    config = _config_from_arguments(arguments)
    scheduler = create_scheduler(arguments.scheduler, drr_quantum=config.drr_quantum)
    run = simulate(
        trace.requests,
        config=config,
        scheduler=scheduler,
        source_trace_sha256=trace.sha256,
    )
    report = calculate_metrics(run)
    write_run_artifacts(arguments.output, run, report)
    print(json.dumps(report.summary.to_dict(), sort_keys=True))
    return 0


def _benchmark(arguments: argparse.Namespace) -> int:
    entries = run_scenario(arguments.scenario, arguments.output)
    print(
        json.dumps(
            {
                "output": str(arguments.output),
                "runs": [label for label, _, _ in entries],
                "trace_sha256": entries[0][1].trace_sha256,
            },
            sort_keys=True,
        )
    )
    return 0


def _benchmark_suite(arguments: argparse.Namespace) -> int:
    entries = run_benchmark_suite(arguments.root, arguments.output)
    print(
        json.dumps(
            {
                "output": str(arguments.output),
                "scenario_count": len(entries),
                "run_count": sum(entry.run_count for entry in entries),
            },
            sort_keys=True,
        )
    )
    return 0


def _materialize_suite(arguments: argparse.Namespace) -> int:
    paths = materialize_benchmark_suite(arguments.root)
    print(json.dumps({"scenarios": [str(path) for path in paths]}, sort_keys=True))
    return 0


def _config_from_arguments(arguments: argparse.Namespace) -> SimulationConfig:
    return SimulationConfig(
        workers=arguments.workers,
        capacity=arguments.capacity,
        horizon=arguments.horizon,
        queue_timeout=arguments.queue_timeout,
        starvation_threshold=arguments.starvation_threshold,
        drr_quantum=arguments.drr_quantum,
    )
