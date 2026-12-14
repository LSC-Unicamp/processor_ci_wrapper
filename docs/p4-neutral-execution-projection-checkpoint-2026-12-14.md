# Phase 4 neutral execution projection checkpoint

`resolve_wrapper_inputs` now returns the shared resolver's `execution` settings in its detached Wrapper-facing projection. The policy and `effective_job_digest` come from the same immutable `EffectiveJob`. A caller may change its projection copy without changing the job. The projection preserves the resolver's default, reviewed core exception, and request precedence; it does not infer policy from a flat config.

This is a bounded WRAP-02/CFG-02 migration step. `main.py` still consumes flat configs for production generation and does not execute a neutral job from this projection. The historical five-case API capture still contains intercepted argv only, and global command equivalence remains unavailable. WRAP-02 and CFG-02 remain Open; P4-A, P4-B and the selected P4-C gate remain Closed at their recorded profiles. No frozen checklist criterion or gate denominator changes.

Validation: `python -m pytest -q tests/test_neutral_input.py` (5 passed) and `git diff --check`.
