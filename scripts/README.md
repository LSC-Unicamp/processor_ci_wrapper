# Wrapper scripts by role

`main.py` is Wrapper's public generation command and `run-all.sh` is its
existing batch command. The runnable files directly under `scripts/` are
saved capture, replay, and qualification commands. Their paths and bytes can
be part of immutable evidence, so moving or rewriting them requires a new
receipt; an old receipt must keep describing its original command.

The [runnable command catalog](commands.md) lists all 65 current entry files
by role. Preserve the invocation and environment recorded in each receipt.
For a consistent invocation from this repository root, use
`PYTHONPATH=.:scripts python scripts/<name>.py ...`: some existing commands
import `core`, while others import sibling scripts. Many commands derive the
repository root from `__file__`; grouping their source files under a deeper
directory would change that root and invalidate both the command and its
historical source pin.

| Role | Location | Examples |
| --- | --- | --- |
| Legacy and CFG-02 final-job capture | `scripts/cfg02_*.py`, `scripts/legacy_wrapper_capture.py` | Effective argv and source comparisons. |
| Reproducible qualification commands | Flat `scripts/p0*.py`, `scripts/p1*.py`, `scripts/p2*.py`, `scripts/p4*.py` | Pinned capture, replay, and bounded HDL jobs. These remain callable at their recorded paths. |
| Private qualification oracles | `scripts/qualification/oracles/` | Saved ACT fetch, load, wait, and final-state comparisons. |
| Private qualification support | `scripts/qualification/support/` | ACT memory map and disposable strict overlay construction. |

The thirteen private helper files have no command entry point. Each old
`scripts/<name>.py` path is a relative symlink to its single source file under
`qualification/`. Existing runner imports, test imports, source hashes, and
path-pinned receipts therefore continue to read the same bytes. Do not copy a
helper back to the flat directory or add another executable alias.

New reusable production behavior belongs in `core/`, with tests under
`tests/`. Add a new runner only when its command and evidence cannot be
expressed by an existing test or runner.
