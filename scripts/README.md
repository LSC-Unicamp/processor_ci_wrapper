# Wrapper scripts by role

`main.py` is Wrapper's public generation command and `run-all.sh` is its
existing batch command. The 42 runnable files directly under `scripts/` are
saved capture, replay, and qualification commands. Canonical filenames now
describe the core, protocol or task. Phase IDs belong in checkpoints, not in
executable names.

The [runnable command catalog](commands.md) lists all 69 current entry files
by role. Preserve the invocation and environment recorded in each receipt.
For a consistent invocation from this repository root, use
`PYTHONPATH=.:scripts python scripts/<name>.py ...`: some existing commands
import `core`, while others import sibling scripts. Current local qualification
uses `python3 -m scripts.qualification_tiers <tier> --artifact-root <fresh-dir>`.
The runnable scripts remain flat because many derive the repository root from
`__file__`. Historical receipts retain their original command and source pin;
byte-for-byte reproduction requires their recorded checkout.

| Role | Location | Examples |
| --- | --- | --- |
| Final-job and legacy capture | Flat `scripts/`, catalogued under final-job and baseline | Effective argv and source comparisons. |
| Directed qualification | Flat `scripts/`, catalogued under behavioral qualification | Pinned capture, replay, and bounded HDL jobs. |
| Local tier orchestration | `scripts/qualification_tiers.py` | Focused schema, protocol, core and on-demand broad tiers. |
| Directed real-core probes | `tests/` with local fixtures in `tests/fixtures/` | Explicit programs, bus events, completion, and wiring mutations. |

The architectural-test runner and its private oracle chain were retired from
the current tree. Old receipts and static reference fixtures remain immutable
and refer to their historical checkout. See the
[directed probe contract](../docs/custom-wrapper-probe-contract.md) for the
current test boundary.

New reusable production behavior belongs in `core/`, with tests under
`tests/`. Add a new runner only when its command and evidence cannot be
expressed by an existing test or runner.
