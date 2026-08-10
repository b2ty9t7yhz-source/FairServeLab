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

Regenerate the catalog with:

```bash
fairservelab materialize-suite --root benchmarks
```

All inputs are synthetic and contain no patient data.
