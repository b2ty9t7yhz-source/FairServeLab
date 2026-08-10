# Scheduler Specifications

All schedulers are work-conserving, deterministic, tenant-local FIFO where
applicable, and non-preemptive. Lower integer priority values are more urgent.
DRR and SCFQ use offline `service_time` as request cost.

## FIFO

Choose the earliest enqueued request. Equal-time arrivals are inserted by
request ID because the trace parser establishes that order.

```text
enqueue: append to tail
dequeue: remove from head
```

Enqueue and dequeue are `O(1)`. Tests cover insertion order, empty queues, and
head-of-line behavior in controlled scenarios.

## Strict Priority

Choose the minimum tuple:

```text
(priority, arrival_time, request_id)
```

The active heap provides `O(log n)` enqueue and amortized `O(log n)` dequeue.
Arbitrary timeout removal is `O(1)` with lazy heap cleanup. Tests cover priority
overtaking, FIFO-compatible ties, removal, and a starvation scenario.

## Round Robin

Each active tenant owns a FIFO queue. Dispatch one request from the tenant at
the head of the active ring, then move a still-nonempty tenant to the tail.

Normal enqueue and dequeue are `O(1)`. Removing the final timed-out request for
a tenant includes an `O(T)` active-ring removal. Tests cover rotation, tenant
reactivation, FIFO order within a tenant, and empty-tenant removal.

## Deficit Round Robin

For tenant `i`:

```text
quantum_i = base_quantum * weight_i
deficit_i += quantum_i once when a tenant visit starts
dispatch while head_cost <= deficit_i
deficit_i -= head_cost after dispatch
```

Unused deficit carries to the tenant's next visit and resets when its queue
becomes empty. The implementation explicitly remembers whether the current
visit already received quantum; it never adds quantum once per engine
`dequeue` call.

Enqueue is `O(1)`. Successful dequeue is amortized `O(1)` under the usual
request-cost/quantum condition. A cost much larger than quantum may require
several tenant visits. Tests cover carry, reset, weighted turns, timeouts, and
heterogeneous cost.

## Self-Clocked Fair Queueing

For request `k` from tenant `i`:

```text
F(i, k) = max(F(i, k - 1), V(arrival)) + service_time / weight_i
```

The scheduler selects the smallest finish tag and advances virtual time to that
tag. Exact rational arithmetic avoids floating-point ordering changes.

Tag computation is `O(1)`; heap enqueue and dequeue are `O(log n)`. Tests use
hand-computed weighted finish order and stale-entry removal. Tags assigned to
later requests are not recomputed if an earlier queued request times out.

## Bounded admission

Admission is separate from scheduling:

```text
admit if queued + running < capacity
otherwise reject with reason capacity
```

The decision is `O(1)`. Completion and timeout free capacity before arrivals at
the same timestamp are evaluated.
