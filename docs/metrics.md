# Metrics

Let the fixed observation horizon be `H` microseconds.

## Outcomes

- Acceptance rate: `accepted / arrivals`
- Rejection rate: `rejected / arrivals`
- Timeout rate: `timed_out / accepted`
- Throughput: requests completed by `H` divided by `H / 1_000_000`

Raw counts are always written with rates.

## Latency

- Latency: `completion_time - arrival_time`
- Queueing delay: `start_time - arrival_time`
- Slowdown: `latency / service_time`

Percentiles use the explicitly recorded nearest-rank method. Completed requests
that drain after the horizon remain in latency distributions. Rejected and
timed-out requests are reported separately and are not assigned invented
latencies.

## Deadlines

The denominator is accepted requests with a deadline. A miss is a completion
after the deadline or a timed-out request that never completes.

## Starvation proxy

Finite simulations cannot prove infinite postponement. V1 counts an accepted
request when its completed queueing delay or timeout wait is at least the
scenario's `starvation_threshold`. Every run labels this as
`threshold_proxy`.

## Weighted Jain fairness

For tenant `i`, let `B_i` be service delivered inside `[0, H]` and `w_i` its
weight. FairServeLab uses `x_i = B_i / w_i` and computes:

```text
J = (sum(x_i) ** 2) / (n * sum(x_i ** 2))
```

If no tenant receives service, the value is undefined. The calculation includes
every tenant in the trace; a tenant with little demand can therefore lower or
distort the interpretation. The metric is most meaningful in saturated-demand
scenarios.

## Queue length

The engine emits post-event queue samples. Average queue length is the exact
step-function area under `Q(t)` on `[0, H]`, divided by `H`. Maximum queue
length uses samples no later than `H`.

## Little's Law

V1 does not present `L = lambda * W` as an invariant for arbitrary finite
bursts. It requires stable populations and consistent boundaries. A future
steady-state analysis may use it as a scoped sanity check, not a universal
correctness proof.
