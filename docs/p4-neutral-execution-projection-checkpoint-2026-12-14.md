# Phase 4 neutral execution projection checkpoint

`resolve_wrapper_inputs` now returns the shared resolver's `execution` settings in its detached Wrapper-facing projection. The policy and `effective_job_digest` come from the same immutable `EffectiveJob`. A caller may change its projection copy without changing the job. The projection preserves the resolver's default, reviewed core exception, and request precedence; it does not infer policy from a flat config.

This is a bounded WRAP-02/CFG-02 migration step. `main.py` still consumes flat configs for production generation and does not execute a neutral job from this projection. The historical five-case API capture still contains intercepted argv only, and global command equivalence remains unavailable. WRAP-02 and CFG-02 remain Open; P4-A, P4-B and the selected P4-C gate remain Closed at their recorded profiles. No frozen checklist criterion or gate denominator changes.

Validation: `python -m pytest -q tests/test_neutral_input.py` (5 passed) and `git diff --check`.

## Remaining fixed-gate work

The original [roadmap](../processorci_wrapper_roadmap.md) and [frozen checklist](project-progress-checklist.md) still require a production consumer of the neutral effective job for WRAP-02. This needs a reviewed mapping of the resolver's execution settings to Wrapper's timeout, image/program and backend arguments, plus a final executed-job receipt that proves the selected inputs, library/generics, command order and unchanged legacy path. The shared execution resolver accepts policy keys without prescribing those Wrapper argument mappings; this commit deliberately does not invent them. The accepted AHB P4-C receipt covers its exact SV/VHDL profile but cannot prove a global flat-config migration. The historical neorv32 API capture did not run a final job, so executable historical equality cannot be manufactured from it.

For the existing Phase 4 status, the three finite P4 gates can stay Closed while WRAP-02 and CFG-02 stay Open under their original criteria. A decision to treat the selected eight-route P4 evidence as completion of the parent Phase 4 while deferring neutral production migration would change the parent task scope and requires owner review under the phase-scope policy.
