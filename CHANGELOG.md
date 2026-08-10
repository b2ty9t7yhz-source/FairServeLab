# Changelog

## Unreleased

- Added scenario schema v2 with required trace SHA-256 pinning.
- Added trace and scenario preflight validation commands.
- Added software and scenario provenance to generated benchmark artifacts.
- Preserved read compatibility for unpinned schema v1 scenarios.

## 0.1.0 — 2026-08-10

- Added immutable request and terminal-result contracts.
- Added deterministic CSV trace validation and fixed-seed generation.
- Added bounded admission and five scheduler implementations.
- Added deterministic discrete-event replay and structured event logs.
- Added aggregate and per-tenant metrics.
- Added CSV, JSON, JSONL, Markdown, and PNG artifacts.
- Added eleven controlled synthetic benchmark scenarios.
- Added a one-command full-suite runner with scenario and trace provenance.
- Added unit, integration, property-based, CLI, and deterministic artifact tests.
- Added strict source type checking and a 90% coverage gate.
- Added CI and architecture, metrics, methodology, and limitation docs.
- Added reproduced benchmark evidence and a related-work boundary.
