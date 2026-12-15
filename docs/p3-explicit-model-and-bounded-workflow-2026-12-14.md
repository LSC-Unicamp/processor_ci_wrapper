# Phase 3 explicit model and bounded workflow checkpoint

This checkpoint closes the two remaining frozen Phase 3 bullets. It does not
change the checklist denominator or qualify additional public bus routes.

## Generation boundary

`python main.py` now uses authored `interface` or `interface_sv` and
`connections` or `connections_sv` without choosing an Ollama model. If either
required field is absent, generation returns a specific error before sending
a prompt. The existing `-m/--model` syntax explicitly selects the legacy
inference route. That route also requires an explicit `OLLAMA_HOST` or the
historical `SERVER_URL`; the fixed remote endpoint and ordinary CLI model
default are gone. Selected deterministic and `--validate` commands retain
their existing arguments. The direct `connect_interfaces` helper retains its
legacy default for callers of that compatibility API; ordinary generation
never reaches it without an explicit `-m` selection.

## Workflow boundary

The model-neutral workflow CLI remains the only process boundary used by the
optional MCP facade. Each private state directory now saves an owner-only,
locked call ledger. It permits at most 128 read or inspection operations,
16 proposals or renders, 16 compiler operations, 16 validation operations,
and one hour from its first call. Patch validation reserves compile and
simulation capacity together; the paired state-machine matrix reserves eight
units of each before starting. Calls reserve capacity before work, so a
failed or interrupted request still counts. Existing one-shot attempt markers
prevent a compiler or oracle from rerunning for the same candidate or result
ID. The CLI checks 12 GiB available memory and 4 GiB free scratch before
heavy operations. Heavy subprocesses inherit 8 GiB address-space and 2 GiB
per-file limits; a result with more than 2 GiB measured scratch is rejected.

Compilation and fixed-oracle validation now stage hash-checked source,
candidate, and selected dependency bytes in disposable private worktree
directories. The VexRiscv state-machine replay stages the failed, known-good,
and proposed endpoints separately. The Vex fixed oracle also checks its own
pinned production source path; its proposed endpoint and candidate are staged
copies. Temporary directories are removed after the attempt. Saved records
retain input digests, tool and command evidence, first mismatch, result IDs,
and bounded output tails. Read-result operations do not launch tools, and
comparison cannot promote a candidate.

The earlier [PicoRV32 and VexRiscv independent repair review](p3-real-core-repair-guard-review-2026-12-14.md)
still supplies the curated real-core acceptance and forbidden-edit controls.
This checkpoint adds no broad HDL repair or arbitrary route claim.

## Verification

- The directly affected legacy prompt, route, ordering, and VHDL call suites
  passed: 81 tests and 27 subtests.
- The Phase 3 workflow, real-core repair, explicit model, and budget suite
  passed 41 cases initially; two Vex cases exposed an original-path oracle
  check, which was changed to verify the staged source digest. Both cases
  passed on targeted rerun.
- Six focused explicit-model and budget cases passed after the resource
  limits were added. One selected CLI compile case also passed. The MCP
  facade and fixed-oracle repair pair passed two cases. The paired
  state-machine repair case passed once.
- Python syntax and `git diff --check` passed. These runs make no new
  production route or Phase 4 claim.
