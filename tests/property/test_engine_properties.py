from hypothesis import given, settings
from hypothesis import strategies as st

from fairservelab.config import SchedulerName, SimulationConfig
from fairservelab.contracts import Request, RequestState
from fairservelab.engine import simulate
from fairservelab.schedulers import create_scheduler


@settings(max_examples=40, deadline=None)
@given(
    service_times=st.lists(
        st.integers(min_value=1, max_value=20), min_size=1, max_size=20
    ),
    arrivals=st.lists(st.integers(min_value=0, max_value=30), min_size=1, max_size=20),
    scheduler_name=st.sampled_from(list(SchedulerName)),
    workers=st.integers(min_value=1, max_value=4),
    capacity_extra=st.integers(min_value=0, max_value=10),
)
def test_terminal_partition_and_resource_bounds(
    service_times: list[int],
    arrivals: list[int],
    scheduler_name: SchedulerName,
    workers: int,
    capacity_extra: int,
) -> None:
    count = min(len(service_times), len(arrivals))
    requests = tuple(
        Request(
            request_id=f"r{index:03d}",
            tenant_id=f"tenant-{index % 3}",
            arrival_time=arrivals[index],
            service_time=service_times[index],
            priority=index % 3,
            weight=1 + index % 3,
        )
        for index in range(count)
    )
    capacity = workers + capacity_extra
    config = SimulationConfig(
        workers=workers,
        capacity=capacity,
        horizon=30,
        queue_timeout=None,
        starvation_threshold=20,
        drr_quantum=5,
    )

    run = simulate(
        requests,
        config=config,
        scheduler=create_scheduler(scheduler_name, drr_quantum=5),
    )

    assert len(run.results) == count
    assert len({result.request.request_id for result in run.results}) == count
    assert all(
        result.state
        in {
            RequestState.COMPLETED,
            RequestState.REJECTED,
            RequestState.TIMED_OUT,
        }
        for result in run.results
    )
    assert all(sample.running <= workers for sample in run.queue_samples)
    assert all(sample.in_system <= capacity for sample in run.queue_samples)
    for result in run.results:
        if result.state is RequestState.COMPLETED:
            assert result.start_time is not None
            assert result.completion_time is not None
            assert result.completion_time == (
                result.start_time + result.request.service_time
            )
