# Related Work and Project Boundary

FairServeLab is an offline experiment framework. It does not enforce traffic in
a live proxy or service, and it does not claim to replace the systems below.
This comparison identifies the narrower purpose of the project.

| System | Primary purpose | Relevant overlap | FairServeLab's separate scope |
| --- | --- | --- | --- |
| [Netflix concurrency-limits](https://github.com/Netflix/concurrency-limits) | Java library for adaptive service concurrency limits, with gRPC, servlet, and executor integrations | Concurrency control, queueing signals, rejection | Replays one fixed trace across admission and scheduling policies without a live service |
| [Envoy Adaptive Concurrency](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/adaptive_concurrency_filter.html) | Dynamically adjusts outstanding upstream requests from measured latency | Admission, latency, overload protection | Uses deterministic oracle-cost simulation; adaptive control is explicitly outside V1 |
| [Envoy Local Rate Limit](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/local_rate_limit_filter.html) | Enforces token-bucket request limits in a running proxy | Request admission and rejection | Does not implement token buckets or proxy enforcement |
| [Envoy Overload Manager](https://www.envoyproxy.io/docs/envoy/latest/configuration/operations/overload_manager/overload_manager) | Connects resource-pressure monitors to load-shedding actions | Overload response and refusal of work | Has no resource monitor or production load-shedding path |
| [ns-3 queue disciplines](https://www.nsnam.org/docs/models/html/queue-discs.html) | Models packet scheduling and policing in a network simulator | Queueing disciplines and controlled simulation | Models application requests, tenant weights, deadlines, outcomes, and request-level reports rather than packets and network devices |

## Differentiation

The project concentrates on one reviewable question:

> Given identical request arrivals and costs, how do bounded admission and
> scheduling policy change latency, throughput, outcomes, and per-tenant
> fairness?

The answer is supported by versioned synthetic traces, explicit event
semantics, fixed control variables, request-level output, per-tenant metrics,
trace hashes, and deterministic artifacts. That evidence is useful for
learning and policy analysis, but it is not evidence of production safety or
real-server performance.

## V1 boundary

Included:

- fixed-capacity admission;
- FIFO, Strict Priority, Round Robin, DRR, and SCFQ;
- deterministic discrete-event replay;
- controlled synthetic scenarios; and
- structured metrics and artifacts.

Deferred:

- adaptive concurrency;
- live HTTP or RPC traffic;
- cost estimation;
- distributed coordination;
- autoscaling and resource feedback; and
- production policy recommendations.
