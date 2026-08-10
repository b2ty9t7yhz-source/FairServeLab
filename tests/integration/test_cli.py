import json
import shutil
from pathlib import Path

import pytest

from fairservelab import __version__
from fairservelab.cli import main


def test_generate_and_run_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trace_path = tmp_path / "trace.csv"
    assert (
        main(
            [
                "generate",
                "--output",
                str(trace_path),
                "--requests",
                "12",
                "--tenants",
                "3",
                "--seed",
                "1729",
                "--horizon",
                "100",
                "--minimum-service-time",
                "1",
                "--maximum-service-time",
                "4",
            ]
        )
        == 0
    )
    generated = json.loads(capsys.readouterr().out)
    assert generated["trace"] == str(trace_path)
    assert len(generated["sha256"]) == 64
    assert trace_path.is_file()
    assert trace_path.with_suffix(".manifest.json").is_file()

    assert main(["validate-trace", "--trace", str(trace_path)]) == 0
    validated = json.loads(capsys.readouterr().out)
    assert validated["request_count"] == 12
    assert validated["tenant_count"] == 3
    assert validated["trace_sha256"] == generated["sha256"]

    output = tmp_path / "run"
    assert (
        main(
            [
                "run",
                "--trace",
                str(trace_path),
                "--output",
                str(output),
                "--scheduler",
                "drr",
                "--workers",
                "2",
                "--capacity",
                "12",
                "--horizon",
                "100",
                "--drr-quantum",
                "2",
            ]
        )
        == 0
    )
    summary = json.loads(capsys.readouterr().out)
    assert summary["arrivals"] == 12
    assert summary["policy"] == "drr"
    assert (output / "run.json").is_file()
    assert (output / "events.jsonl").is_file()


def test_materialize_and_benchmark_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    benchmark_root = tmp_path / "benchmarks"
    assert main(["materialize-suite", "--root", str(benchmark_root)]) == 0
    materialized = json.loads(capsys.readouterr().out)
    assert len(materialized["scenarios"]) == 11

    output = tmp_path / "comparison"
    scenario = benchmark_root / "scenarios" / "no_contention.json"
    assert main(["validate-scenario", "--scenario", str(scenario)]) == 0
    validated = json.loads(capsys.readouterr().out)
    assert validated["schema_version"] == 2
    assert validated["software_version"] == __version__
    assert validated["trace_digest_pinned"] is True
    assert validated["request_count"] == 15
    assert validated["tenant_count"] == 3
    assert validated["run_count"] == 5
    assert (
        validated["trace_sha256"]
        == json.loads(scenario.read_text(encoding="utf-8"))["trace_sha256"]
    )
    assert (
        main(
            [
                "benchmark",
                "--scenario",
                str(scenario),
                "--output",
                str(output),
            ]
        )
        == 0
    )
    benchmarked = json.loads(capsys.readouterr().out)
    assert benchmarked["runs"] == [
        "fifo",
        "strict_priority",
        "round_robin",
        "drr",
        "scfq",
    ]
    assert (output / "comparison.json").is_file()

    single_root = tmp_path / "single-benchmark"
    (single_root / "scenarios").mkdir(parents=True)
    (single_root / "traces").mkdir()
    shutil.copy2(scenario, single_root / "scenarios" / scenario.name)
    for source in (benchmark_root / "traces").glob("no_contention.*"):
        shutil.copy2(source, single_root / "traces" / source.name)

    suite_output = tmp_path / "suite-output"
    assert (
        main(
            [
                "benchmark-suite",
                "--root",
                str(single_root),
                "--output",
                str(suite_output),
            ]
        )
        == 0
    )
    suite = json.loads(capsys.readouterr().out)
    assert suite["scenario_count"] == 1
    assert suite["run_count"] == 5
    assert (suite_output / "suite.json").is_file()
    assert (suite_output / "suite.md").is_file()


def test_command_errors_are_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = main(
        [
            "run",
            "--trace",
            str(tmp_path / "missing.csv"),
            "--output",
            str(tmp_path / "run"),
            "--scheduler",
            "fifo",
            "--workers",
            "1",
            "--capacity",
            "1",
            "--horizon",
            "10",
        ]
    )

    assert exit_code == 2
    assert capsys.readouterr().err.startswith("error: Cannot read trace")
