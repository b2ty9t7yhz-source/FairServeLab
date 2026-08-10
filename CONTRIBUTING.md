# Contributing

FairServeLab favors small, reviewable changes that preserve deterministic
behavior and explicit benchmark boundaries.

## Development setup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install '.[test]'
```

Reinstall the package after changing source files because the documented setup
uses a regular, reproducible install rather than editable path hooks.

## Required checks

```bash
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m mypy
MPLBACKEND=Agg .venv/bin/python -m pytest
.venv/bin/python -m build
```

The test command enforces at least 90% statement coverage. New scheduler or
engine behavior should include an invariant, failure-path, or ordering test—not
only a snapshot assertion.

## Benchmark changes

When changing a built-in scenario:

1. change one controlled variable at a time;
2. regenerate the trace and manifest through `materialize-suite`;
3. record the scheduler configuration and trace SHA-256;
4. run the complete suite;
5. update documented results only from generated artifacts; and
6. explain why the result remains simulated rather than production evidence.

Do not add patient, customer, or production trace data. All committed workloads
must be synthetic and reviewable.

## Pull requests

Keep commits focused and describe:

- the invariant or question being addressed;
- the behavior before and after the change;
- the commands used for verification; and
- any limitation that remains.
