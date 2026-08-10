# Event Semantics

## Time

All input and output times are nonnegative integer microseconds. Wall-clock
time is never used to decide simulated outcomes.

## Same-timestamp order

At each logical timestamp, the engine performs:

1. Complete running requests, sorted by request ID.
2. Expire queued requests whose timeout is reached, sorted by request ID.
3. Process arrivals, sorted by request ID.
4. Dispatch queued requests until all workers are occupied or the queue is
   empty.
5. Record the final queue and running counts for that timestamp.

Consequences:

- A completion releases admission capacity before an arrival at the same time.
- An already queued request whose timeout equals a completion time expires
  before it can use the newly freed worker.
- New arrivals compete with preexisting queued work only during the final
  scheduling step.

## Lifecycle

```text
ARRIVED -> REJECTED
ARRIVED -> ADMITTED -> QUEUED -> RUNNING -> COMPLETED
ARRIVED -> ADMITTED -> QUEUED -> TIMED_OUT
```

Deadline miss is a derived result, not a lifecycle state. A completed request
may finish after its deadline. A timed-out request with a deadline is a miss
because it never completes. A rejected request was never admitted and is not
included in the deadline-miss denominator.

## Observation horizon and drain

Every trace arrival must occur no later than the scenario horizon. Throughput,
queue integration, and delivered service use the fixed horizon. After the
horizon, the simulator drains admitted work to preserve complete latency and
terminal-outcome accounting. The drain duration is reported separately and
does not change the throughput denominator.
