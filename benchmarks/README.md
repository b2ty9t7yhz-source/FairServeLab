# V1 Benchmark Catalog

The catalog contains eleven deterministic synthetic scenarios:

1. `no_contention`
2. `burst_overload`
3. `noisy_neighbor`
4. `head_of_line`
5. `priority_starvation`
6. `weighted_saturation`
7. `heterogeneous_cost`
8. `mixed_deadlines`
9. `admission_sweep`
10. `idle_credit_reset`
11. `simultaneous_events`

CSV traces and manifests live in `traces/`; versioned scenario controls live in
`scenarios/`. Except for `admission_sweep`, each scenario replays all five V1
schedulers. `admission_sweep` holds FIFO fixed while changing only capacity.
Every built-in scenario uses schema v2 and pins the expected trace SHA-256, so
a changed trace is rejected before any simulation artifacts are written.

Regenerate the catalog with:

```bash
fairservelab materialize-suite --root benchmarks
```

Preflight a trace or scenario with:

```bash
fairservelab validate-trace \
  --trace benchmarks/traces/weighted_saturation.csv
fairservelab validate-scenario \
  --scenario benchmarks/scenarios/weighted_saturation.json
```

Run all 11 scenarios and 53 policy replays with:

```bash
fairservelab benchmark-suite --root benchmarks --output results/v1
```

The resulting `suite.json` records the software version, scenario schema and
digests, trace digests, replay counts, and relative output paths. To inspect
one controlled claim in isolation:

```bash
fairservelab benchmark \
  --scenario benchmarks/scenarios/weighted_saturation.json \
  --output results/weighted_saturation
```

All inputs are synthetic and contain no patient data.
