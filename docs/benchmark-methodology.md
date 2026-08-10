# Benchmark Methodology

## Controlled comparisons

A scheduling scenario holds constant:

- trace bytes and SHA-256
- worker count
- capacity
- observation horizon
- timeout semantics
- starvation threshold
- tenant weights
- priority interpretation
- event ordering
- cost source
- percentile definition

Only the scheduler changes. The `admission_sweep` scenario instead holds FIFO
constant and changes only system capacity.

## Trace provenance

The built-in catalog contains deterministic handcrafted synthetic traces with
no patient data. Each trace has a manifest with its SHA-256 and generation
method. The general `generate` command additionally supports fixed RNG seeds
and writes the full generator configuration beside its CSV.

Built-in scenarios use scenario schema v2. The required `trace_sha256` field
pins the exact trace bytes expected by the scenario. Both `validate-scenario`
and scenario execution load and validate the CSV, recompute its digest, and
fail before simulation when the observed digest differs. Schema v1 scenarios
remain readable for compatibility, but are explicitly reported as unpinned by
the preflight command.

## Reading results

No single policy is declared the winner. Inspect together:

- terminal outcome counts
- throughput inside the fixed horizon
- latency percentiles
- deadline misses
- starvation proxy
- per-tenant service and slowdown
- weighted Jain fairness
- queue-length evolution

Policy-specific parameters, especially DRR quantum and admission capacity,
must be reported. A favorable result on one synthetic trace does not establish
production superiority.

## Reproduction

Materialize inputs, then run any scenario:

```bash
fairservelab materialize-suite --root benchmarks
fairservelab validate-scenario \
  --scenario benchmarks/scenarios/noisy_neighbor.json
fairservelab benchmark \
  --scenario benchmarks/scenarios/noisy_neighbor.json \
  --output results/noisy_neighbor
```

`comparison.json` and every policy's `run.json` record the software version,
trace digest, and scenario digest used. The full-suite index also records each
scenario's schema version.
