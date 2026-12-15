# Wrapper scripts by role

`main.py` is Wrapper's public generation command and `run-all.sh` is its
existing batch command. The 69 runnable files directly under `scripts/` are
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
| Private qualification oracles | `scripts/qualification/oracles/` | Saved ACT fetch, load, wait, and final-state comparisons. |
| Private qualification support | `scripts/qualification/support/` | ACT memory map and disposable strict overlay construction. |

The thirteen private helper files have no command entry point. They are
imported from `scripts.qualification.oracles` or
`scripts.qualification.support`; the old flat helper symlinks are removed.
Old receipts remain immutable and refer to their historical checkout.

New reusable production behavior belongs in `core/`, with tests under
`tests/`. Add a new runner only when its command and evidence cannot be
expressed by an existing test or runner.
