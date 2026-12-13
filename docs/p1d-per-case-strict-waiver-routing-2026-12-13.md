# P1-D per-test strict warning review route

At Wrapper foundation `837b291`, direct strict SV validation accepted an
exact `strict_warning_waivers` map, including the public `--validate` CLI
route. `run_per_test_validation` forwarded `simulation_mode` and caller flags
but had no reason-map parameter. A strict per-test job that needed an exact
reviewed warning waiver could therefore only fail at the lower validator,
after case images were staged.

The per-test API now accepts an optional map of exact `-Wno-NAME` flags to
nonblank reasons. It checks map type, syntax, `-Wno-fatal`, mode, and equality
with the selected caller warning flags before any case directory is made. It
then passes a separate copy to each validator call. Omission retains the
existing call shape, and compatibility still has its prior argv. This uses
the same bounded flag/reason rule as direct validation; it does not approve
a reason's source-level meaning. The selected map is one per batch, not a
separate policy decision for each `TestCase`.

`python -m pytest -q tests/test_per_test_validation.py -k 'waiver or
result_is_preserved'` passed three pure tests and four rejection subtests,
with five unrelated cases deselected. Syntax and staged diff checks passed;
no HDL tool or simulator ran. The tests check per-case map copies, unchanged
caller inputs, and rejection before image staging or validator invocation.

## Selected CV32E40S strict feasibility

The pinned selected C overlay, core, and flat config used for the accepted
ACT and small matched-core jobs have no `extra_flags` or
`simulation_extra_flags` warning suppressions. A source-only search of the
selected CV32E40S core and C overlay found no `SYNTHESIS`, `SYNTH`,
`EN_EXCEPT`, or `EN_RVZICSR` token. The bundled SV verification top does
contain `` `define SYNTHESIS 1``; the validator orders core sources before
that top, then wrapper, memory and adapters. This source observation does
not by itself prove effective macro visibility across Verilator compilation
units or whether the selected core compiles under strict `-Wall` without
waivers. The earlier CV real-core pair used compatibility and cannot be
relabelled strict.

The bounded next check is one source-pinned strict CV32E40S Verilator build
with the selected C overlay and the existing small five-instruction image,
no caller warning waiver and no broad suppression. Record the exact
effective argv, first compiler diagnostic and its source, then run and
compare the three already accepted data events only if compilation succeeds.
Any warning waiver requires its own exact source-specific reason before a
retry. The original P1-D and M1 criteria remain Open; no frozen checklist
or ledger row was changed.
