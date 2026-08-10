# Reproduced V1 Results

This page records a small, reviewable snapshot from the built-in deterministic
suite. It is evidence about FairServeLab's simulator behavior, not a production
performance claim.

## Reproduction

The snapshot was regenerated from the versioned scenario and trace files on
2026-08-10:

```bash
fairservelab benchmark-suite \
  --root benchmarks \
  --output results/v1
```

The command completed 11 scenarios and 53 policy replays. `suite.json` records
the scenario count, replay count, scenario SHA-256 values, trace SHA-256 values,
and relative output locations. Every scenario directory contains the complete
request, tenant, queue, event, summary, and plot artifacts for each replay.

All time values below are logical microseconds. Throughput means requests
completed within the configured observation horizon per simulated second.
Latency percentiles include admitted requests that drain after the horizon, as
documented in [Metrics](metrics.md).

## Weighted saturation

Three continuously backlogged tenants use weights `1:2:4`; worker count,
capacity, horizon, request costs, and trace bytes remain fixed across policies.

- Trace SHA-256:
  `bc96c8797f2ca3d0aa0633ff45a90cb758e9318f0e9e4621f0e09526bd376553`
- Scenario SHA-256:
  `c885a2111222a889d689b516991f8340f225225ad5ac811e9f510261814e510a`

| Policy | Completed by horizon | Throughput | p95 latency | Weighted Jain fairness |
| --- | ---: | ---: | ---: | ---: |
| FIFO | 30 | 200,000 | 285 | 0.490196 |
| Strict Priority | 30 | 200,000 | 285 | 0.490196 |
| Round Robin | 30 | 200,000 | 285 | 0.777778 |
| DRR | 30 | 200,000 | 285 | 0.991837 |
| SCFQ | 30 | 200,000 | 285 | 0.997699 |

![Throughput and weight-normalized fairness under weighted saturation](assets/weighted-saturation-fairness.png)

In this controlled trace, the policies deliver the same aggregate throughput
inside the horizon while distributing service differently across weights.
Strict Priority matches FIFO because every request has the same priority. These
values are scenario-specific; they do not establish a universally best policy.

## Admission-capacity sweep

This experiment keeps FIFO and the burst trace fixed and changes only total
in-system capacity (`queued + running`).

- Trace SHA-256:
  `2a3301b3ee3c57986dfb26e699632b0c5459b4addfd5b765d777b962801990ed`
- Scenario SHA-256:
  `34791c1c5f619e6953a53ae0337ecf46a1f4c64c209782672d023b5144f0e231`

| Capacity | Completed by horizon | Rejected | Timed out | p95 latency |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 2 | 28 | 0 | 10 |
| 6 | 6 | 24 | 0 | 30 |
| 30 | 16 | 0 | 14 | 80 |

![Terminal outcomes under three admission capacities](assets/admission-capacity-outcomes.png)

For this synchronized burst, additional capacity admits more work but shifts
the observed cost from immediate rejection toward queueing latency and timeout.
That is a controlled tradeoff demonstration, not a capacity recommendation.

## Integrity checks

The automated test suite protects these claims by checking:

- the catalog contains exactly 11 scenarios and 53 declared replays;
- a freshly materialized catalog is byte-identical to every committed scenario,
  trace, and manifest;
- every built-in schema v2 scenario pins and verifies its trace digest before
  replay;
- both representative trace digests match their versioned inputs;
- weighted-saturation fairness values remain stable;
- admission-sweep rejection, timeout, and latency values remain stable; and
- two independent replays emit byte-identical JSON, CSV, JSONL, Markdown, and
  PNG artifacts in the same environment.
