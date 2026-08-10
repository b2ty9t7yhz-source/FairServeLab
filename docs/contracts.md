# Request and Result Contracts

This document defines the initial immutable contracts for FairServeLab. It
does not define trace parsing, simulation event ordering, scheduling policy
behavior, or aggregate metrics.

## Request

| Field | Type | Invariant |
| --- | --- | --- |
| `request_id` | `str` | Nonblank and unique within a trace |
| `tenant_id` | `str` | Nonblank |
| `arrival_time` | `int` | Logical microseconds, at least zero |
| `service_time` | `int` | Logical microseconds, greater than zero |
| `priority` | `int` | At least zero; smaller values mean higher priority |
| `weight` | `int` | Greater than zero |
| `deadline` | `int \| None` | Absolute logical time, at least `arrival_time` |

Trace-level uniqueness and same-tenant weight consistency will be enforced by
the future trace parser. A single `Request` cannot validate properties that
depend on other records.

## Lifecycle

The only legal state transitions are:

```text
ARRIVED -> ADMITTED
ARRIVED -> REJECTED
ADMITTED -> QUEUED
QUEUED -> RUNNING
QUEUED -> TIMED_OUT
RUNNING -> COMPLETED
```

`COMPLETED`, `REJECTED`, and `TIMED_OUT` are terminal states and have no legal
outgoing transitions.

## Terminal result

A `RequestResult` must use exactly one terminal state.

### Completed

- `start_time` and `completion_time` are required.
- `start_time >= arrival_time`.
- `completion_time == start_time + service_time`.
- Timeout and rejection fields are absent.

### Rejected

- `rejection_reason` is required.
- The current V1 reason is `capacity`.
- Start, completion, and timeout fields are absent.
- A rejected request was not admitted and is not counted as a deadline miss.

### Timed out

- `timeout_time` is required and cannot precede arrival.
- Start, completion, and rejection fields are absent.
- A timed-out request was admitted.
- If it had a deadline, it is considered a deadline miss because it will never
  complete.

Deadline status is derived from the immutable request and terminal result; it
is not stored as a separately mutable flag.
