# P2-C selected-profile closure decision

**Decision: P2-C Closed for one declared finite profile.** This decision applies
only to the public Python `build_wrapper` selection with
`typed_sv_direct=TypedSVDirectSelection(...)` and
`typed_sv_direct_validate=True`, one regular SystemVerilog source with no
`` `include`` directive, an exact Wishbone Single config, a source SHA-256 pin,
and an explicit ten-port identity `ConnectionPlan`. Other public generation
routes remain available as compatibility paths outside this P2-C-certified
profile. This uses the original three P2-C clauses in the frozen ledger and
does not change the checklist, gate denominator, or M2 status. P2-A and P2-B
remain Open.

| Frozen clause | Accepted evidence for this profile |
| --- | --- |
| Ordered authored selection and discovered closure stay separate; config and source bytes unchanged | The config selects exactly one ordered source. The typed route rejects includes before observation or staging, so this profile has no additional source dependency to discover. It pins the selected source and config bytes, performs fresh Verilator port observation, and uses a private candidate directory. The source and config hashes matched before and after each current-tip job. Include-bearing, generated, external and multi-source inputs are unsupported in this profile. |
| Input digests and candidate output verified before promotion | The source pin, parsed config bytes, tool-observed port pin and checked plan govern rendering. The candidate is hashed and linted. With `typed_sv_direct_validate=True`, the model-free validator runs on the staged candidate; candidate, source path/bytes and config bytes are rechecked before replacement, including when validation raises. A passing runtime verdict with a signature permits promotion. The accepted [staged positive/negative checkpoint](p2c-typed-staged-validation-2026-12-13.md) showed the positive candidate promoted and a compiled/running signature-missing candidate left the prior wrapper byte-identical. The final digest check and `os.replace` remain separate operations; this clause requires verification before promotion, not an atomic filesystem transaction against a same-user concurrent writer. |
| Pinned known-good fixture wrappers regenerate and validate reproducibly | The earlier [two-job repeat](p2c-typed-sv-direct-repeat-2026-12-13.md) matched pinned wrapper bytes and normalized tool commands. After staged validation and public protocol admission were integrated, **two further staged-positive jobs at the same accepted source tip `c32e2c4`** ran in separate temporary roots. Each passed the 12 GiB memory and 4 GiB `/tmp` preflight, made five zero-exit tool calls (two Verilator JSON observations, lint, validator compile, validator run), returned the pinned wrapper SHA-256 `4a2f115a3d1fec05c370c1de4926d1d287238907b719b2e71744ef95e8e72043`, and promoted only after the model-free runtime validator passed. Their normalized argv sequences match byte for byte. The [two-job receipt](p2c-selected-staged-repeat-2026-12-13.json) retains exact and normalized argv, return codes and input/output pins. |

The current-tip staged jobs used the existing fixture constants and
`selection()` in `tests/test_p2c_typed_sv_direct_repeat.py`; each called
`main.build_wrapper(..., typed_sv_direct_validate=True)` once. Both selected
source SHA-256 values were
`7a16706579f75ac319a5d1ba7b3549df5e175293007ad0840e103e28dc5de4fc`,
config SHA-256 values were
`e8751bbeff86d6e5e1de43787f674105933402f0cd101f6d2af57444e4957d25`,
and canonical plan SHA-256 values were
`c630b8e34adc78f1b34b5f1b8c17b93384a2836ea56404062f24d71cdf1cbc9a`.
The fresh jobs took 4.946 and 4.970 seconds. No new test or simulator suite
was added for this low-risk decision review.

The validator reports **signature smoke**, not protocol or ISA qualification.
The separate bounded P2-B delayed-ACK runtime fixture supplies one bus check
but does not widen P2-C's declared profile. Legacy model-generated, overlay,
VHDL, include-bearing, multi-source and opt-in typed calls without staged
validation do not receive this closure claim. P2-A, P2-B, parent M2 and wider
Wrapper Phase 2 remain Open under their unchanged criteria.
