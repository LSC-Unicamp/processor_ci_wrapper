# WRAP-02 frozen-scope closure

WRAP-02 is **Closed for its original declared scope**. Its unchanged roadmap
criterion is an effective job that separates validation backend, timeout and
program policy from intrinsic core bindings, records a reproducible command
and outcome, preserves legacy commands, and exercises selected Ibex SV and
NEORV32 VHDL jobs with stage-specific sources, flags, libraries and generics.
The [frozen ledger](active-phase0-1-2-4-freeze-ledger.md) maps WRAP-02 to
P1-D and P4-A/B/C. Those four gates are Closed at their recorded finite
profiles; the P4-A/B support set is the eight selected public routes, while
P4-C's representative prepared final-job profile is AHB-Lite Single SV/VHDL.
This decision changes no gate criterion or denominator.

| Original requirement | Accepted evidence |
| --- | --- |
| Policy comes from a reproducible effective job. | [Neutral production validation](wrap02-neutral-production-validation-2026-12-14.md) resolves backend, timeout, cycles and program image from the shared `EffectiveJob`. The [generated route](wrap02-neutral-generated-sv-checkpoint-2026-12-14.md) consumes that policy while staging a candidate; its receipt pins selected inputs and executed commands. |
| Selected real SV and VHDL jobs retain exact source and tool selections. | The [Ibex, F03x and NEORV32 generation checkpoint](wrap02-real-core-neutral-generation-checkpoint-2026-12-14.md) records executed Verilator/GHDL commands, source order, include and flag choices, VHDL library/generic choices, candidate digests and outcomes. Ibex's selected overlay drift and unavailable historical final-job equality are stated rather than hidden. F03x and NEORV32 wrapper bytes and normalized selected command lists match their comparison jobs. |
| VHDL/SV execution and response comparison uses nonintrusive candidates. | [P1-D](active-phase0-1-2-4-freeze-ledger.md) closes the declared strict/per-case and SV/VHDL response profile; [P4-C](p4c-frozen-selected-ahb-profile-closure-2026-12-14.md) pins actual prepared final SV/VHDL jobs and a same-input VHDL positive/one-bit-mutant response pair. Source and authored config remain unchanged, and candidate promotion is staged. |
| Legacy commands continue to work. | Neutral generation and validation require explicit flags; omitted flags retain the flat path. The saved route tests compare rendered bytes and reject changed neutral inputs before promotion, while the focused legacy compatibility controls pass. |

At this closure review, `python -m pytest -q
tests/test_wrap02_neutral_generated_real_receipts.py
tests/test_wrap02_neutral_receipts.py` passed 7 tests. A second focused command,
`python -m pytest -q tests/test_neutral_generated_sv_route.py
tests/test_neutral_legacy_compatibility.py
tests/test_p4c_ahb_stateful_tip_requalification.py`, passed 8 tests and 5
subtests. Both commands replay saved evidence or pure routes; the accepted
real HDL receipts above were not rerun for this documentation decision.

The neutral route remains explicit. PicoRV32 and VexRiscv have separate
P2-certified generation commands, and the six selected adapter routes retain
their own bounded behavioral validators. Migrating each such command to a
neutral generation flag is not an original WRAP-02 clause and is not implied
by this closure. Global CFG-02 publication, the shared consumer switch,
WRAP-01/03, arbitrary core configurations and ISA correctness remain separate
Open work. The older neutral checkpoints' Open statements describe their
then-current implementation increments; this decision supersedes only their
WRAP-02 status.
