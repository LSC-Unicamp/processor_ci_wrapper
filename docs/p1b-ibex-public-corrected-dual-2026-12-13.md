# P1-B: selected public Ibex Dual response requalification

The selected RV-Bench overlay now has the two-line grant-phase correction from
commit `52973ca`. Wrapper's exact public Ibex overlay allowlist selects its
SHA-256 `7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627`.
Historical negative and candidate receipts retain their older bytes and
outcomes. The containing RV-Bench HEAD during this run was
`c378f4125b5c54e5757df6d41026742fa2e86590`, advanced by a separate
CV overlay change; the selected Ibex overlay, config, core revision, and 65
source bytes were individually checked before the run and recorded in the
[receipt](p1b-ibex-public-corrected-dual-2026-12-13.json).

One public `main.build_wrapper` invocation performed its real source
preprocessing, copied the allowlisted corrected overlay to a private staged
candidate, and promoted that exact digest. The test instrumented the final
validation call to supply two pinned images and full pre-edge trace capture;
the selected source list and `-DPIPELINED_WISHBONE` still came from the public
route. This is a selected public **render/promotion plus real directed
responder** check, not an unmodified default `simulate_to_check` job or an
explicit `validation_backing=dual_separate` admission.

The CORE image began with `LW x2,0(x0)` (`0x00002103`) at byte address zero;
the separate DATA image contained 5 at the same address. The full test passed
once in 19.70 seconds; its Verilator build and simulation subprocesses took
8.546 and 0.005 seconds and both returned zero. The generic validator
reported `pass/runtime/smoke_only`, while the independent two-port edge
monitor passed on 490 sampled edges and 244 total completions. It saw CORE
fetch `0x00002103` at address zero and exactly two DATA completions: read
`(0,5)` at cycle 24, then write `(0x3c,5,sel=0xf)` at cycle 28. The DATA
accepted-event reconciliation passed 2/2, no duplicate DATA write occurred,
and the promoted wrapper digest matched the allowlist. The runtime stdout
SHA-256 was `827abf95c082f25243dcdc7f7324ca6f1ba1b6a8b2d8f6b8c86f8472dddbb2b3`,
equal to the earlier test-only corrected-copy run; scratch use was 5,706,960
bytes.

The original overlay's duplicated response failure is repaired for this
selected 32-bit immediate-ACK Ibex Dual profile. The raw-text role guard still
rejects the overlay's conditional final port, so explicit
`validation_backing=dual_separate` selection is not established. Delayed,
seeded, masked, reset, broader core workloads, non-pipelined mode, and
physical storage arrangements remain outside this one run. P1-B remains
Open; no frozen checklist item or criterion changed.
