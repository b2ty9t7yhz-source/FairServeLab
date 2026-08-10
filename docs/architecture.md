# Architecture

## Data flow

```text
validated CSV trace
        |
        v
bounded admission policy
        |
        v
pluggable scheduler
        |
        v
deterministic event engine
        |
        +--> terminal request results
        +--> structured event log
        +--> queue samples
        +--> service intervals
        |
        v
metrics and versioned artifacts
```

## Boundaries

`Request` and `RequestResult` are immutable contracts. The trace module owns
CSV parsing, cross-record validation, canonical serialization, and SHA-256
provenance. It does not schedule requests.

`BoundedAdmission` decides whether an arrival may enter the system using only
the current queued and running counts. It does not decide execution order.

Every scheduler implements the same enqueue, dequeue, remove, length, and
snapshot interface. It does not advance time, finalize outcomes, or calculate
metrics.

The event engine owns logical time, state transitions, worker occupancy,
timeouts, completion events, and invariant checks. It drains admitted work
after the fixed observation horizon so latency accounting is not truncated.

The metrics layer is read-only. It derives aggregate and per-tenant metrics
from one completed `SimulationRun`. The artifact layer writes stable evidence
and plots without mutating the run.

The benchmark layer loads versioned scenario controls and invokes the same
engine for every labeled policy. `run_benchmark_suite` discovers scenario JSON
in sorted order, rejects unsafe or duplicate scenario names, and writes a
suite-level index containing both scenario and trace digests. It does not alter
the scenario inputs.

## Determinism

- Time values are integer microseconds.
- CSV traces are sorted by `(arrival_time, request_id)`.
- Simultaneous events use a fixed type order.
- Scheduler ties use explicit IDs and arrival times.
- SCFQ tags use exact `Fraction` arithmetic.
- JSON keys and CSV columns have stable order.
- Each run records the exact trace SHA-256 and configuration.

## Worker model

V1 uses identical, non-preemptive workers. A scheduler is called whenever a
worker becomes free. FIFO, priority, RR, and DRR naturally extend to several
workers through sequential deterministic dispatch at the same timestamp.

SCFQ is classically defined for a single server. FairServeLab permits several
workers as an experimental extension by assigning finish tags in deterministic
dispatch order. Formal single-server SCFQ guarantees must not be claimed for
that extension.
