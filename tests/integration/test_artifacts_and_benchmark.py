import hashlib
import json
from pathlib import Path

from PIL import Image

from fairservelab import __version__
from fairservelab.artifacts import write_run_artifacts
from fairservelab.benchmark import load_scenario, run_scenario
from fairservelab.catalog import materialize_benchmark_suite
from fairservelab.config import SimulationConfig
from fairservelab.contracts import Request
from fairservelab.engine import simulate
from fairservelab.metrics import calculate_metrics
from fairservelab.schedulers import FifoScheduler


def test_run_artifacts_are_complete_and_images_are_valid(tmp_path: Path) -> None:
    requests = (
        Request("r1", "a", 0, 5, 0, 1),
        Request("r2", "b", 0, 5, 0, 1),
    )
    config = SimulationConfig(
        workers=1,
        capacity=2,
        horizon=20,
        queue_timeout=None,
        starvation_threshold=10,
        drr_quantum=5,
    )
    run = simulate(requests, config=config, scheduler=FifoScheduler())
    report = calculate_metrics(run)
    output = write_run_artifacts(tmp_path / "run", run, report)

    expected = {
        "run.json",
        "requests.csv",
        "tenants.csv",
        "queue_timeseries.csv",
        "events.jsonl",
        "report.md",
        "plots/queue_length.png",
        "plots/per_tenant_service.png",
    }
    assert expected <= {
        str(path.relative_to(output)) for path in output.rglob("*") if path.is_file()
    }
    payload = json.loads((output / "run.json").read_text(encoding="utf-8"))
    assert payload["cost_source"] == "oracle_trace_service_time"
    assert payload["software_version"] == __version__
    assert "scenario_sha256" not in payload
    for image_path in (output / "plots").glob("*.png"):
        with Image.open(image_path) as image:
            image.verify()


def test_catalog_has_eleven_scenarios_and_deterministic_artifacts(
    tmp_path: Path,
) -> None:
    scenarios = materialize_benchmark_suite(tmp_path / "benchmarks")

    assert len(scenarios) == 11
    assert sum(len(load_scenario(path).runs) for path in scenarios) == 53

    first_output = tmp_path / "first"
    second_output = tmp_path / "second"
    entries = run_scenario(scenarios[-1], first_output)
    run_scenario(scenarios[-1], second_output)
    assert len(entries) == 5
    first_files = sorted(
        path.relative_to(first_output)
        for path in first_output.rglob("*")
        if path.is_file()
    )
    second_files = sorted(
        path.relative_to(second_output)
        for path in second_output.rglob("*")
        if path.is_file()
    )
    assert first_files == second_files
    for relative_path in first_files:
        assert (first_output / relative_path).read_bytes() == (
            second_output / relative_path
        ).read_bytes()
    scenario_sha256 = hashlib.sha256(scenarios[-1].read_bytes()).hexdigest()
    comparison = json.loads(
        (first_output / "comparison.json").read_text(encoding="utf-8")
    )
    run_payload = json.loads(
        (first_output / "runs" / "fifo" / "run.json").read_text(encoding="utf-8")
    )
    assert comparison["software_version"] == __version__
    assert comparison["scenario_sha256"] == scenario_sha256
    assert run_payload["software_version"] == __version__
    assert run_payload["scenario_sha256"] == scenario_sha256


def test_versioned_catalog_matches_materialized_catalog(tmp_path: Path) -> None:
    generated_root = tmp_path / "benchmarks"
    materialize_benchmark_suite(generated_root)
    committed_root = Path(__file__).parents[2] / "benchmarks"

    generated_files = sorted(
        path.relative_to(generated_root)
        for path in generated_root.rglob("*")
        if path.is_file()
    )
    committed_files = sorted(
        path.relative_to(committed_root)
        for path in committed_root.rglob("*")
        if path.is_file() and path.name != "README.md"
    )
    assert generated_files == committed_files
    for relative_path in generated_files:
        assert (generated_root / relative_path).read_bytes() == (
            committed_root / relative_path
        ).read_bytes()
