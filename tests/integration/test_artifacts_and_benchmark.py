import json
from pathlib import Path

from PIL import Image

from fairservelab.artifacts import write_run_artifacts
from fairservelab.benchmark import run_scenario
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
    for image_path in (output / "plots").glob("*.png"):
        with Image.open(image_path) as image:
            image.verify()


def test_catalog_has_at_least_eight_runnable_scenarios(tmp_path: Path) -> None:
    scenarios = materialize_benchmark_suite(tmp_path / "benchmarks")

    assert len(scenarios) >= 8
    entries = run_scenario(scenarios[-1], tmp_path / "results")
    assert len(entries) == 5
    assert (tmp_path / "results" / "comparison.json").is_file()
    assert (tmp_path / "results" / "plots" / "latency_percentiles.png").is_file()
