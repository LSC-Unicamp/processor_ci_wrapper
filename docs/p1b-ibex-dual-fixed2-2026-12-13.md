# Selected Ibex Dual fixed-2 response checkpoint

This is one real Ibex source-native wrapper with two separate 32-bit images. It
extends the accepted public corrected-overlay run with
`-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2` and explicit
`validation_backing="dual_separate"`. It does not qualify the default delay,
other cores or widths, seeded delays, or a generated wrapper. P1-B remains Open.

## Pins and workload

The test starts at Wrapper `9811100326376e660d51cf7328225fa75365b44c`.
The current selected Ibex overlay is SHA-256
`7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627`.
The exact 65 ordered core source hashes are checked against the accepted public
receipt `docs/p1b-ibex-public-corrected-dual-2026-12-13.json`; the selected
core revision is `19592a1fc7ba7e85427906cd4d86b8356b91a45d`. The
containing RV-Bench revision was
`c378f4125b5c54e5757df6d41026742fa2e86590`; it changed for a separate
CV overlay, while the selected Ibex bytes retained their pin. The exact
`internal/memory.sv`, `internal/verification_top.sv`, `internal/soc_main.cpp`,
config, historical overlay, and `/usr/bin/verilator` hashes are checked in the
focused test. `verification_top.sv` forwards the delay macro to both private
Memory instances.

The CORE image is `00002103 02202e23 0000006f` (SHA-256
`4432c1102c07a3b8b3bfdd0fb36dfc78309c8c23f8aaf23f7f336ed190187274`).
The separate DATA image has word zero `00000005`, with zero through word 15
(SHA-256 `2074e66b863d37d86f704868f78fc84891a489b8b2fd3b87416763d5fcd0e54d`).
The independent expected DATA operations are one full-word read at address
zero returning 5, then one full-word write of 5 at address `0x3c`. The
different instruction and data words at address zero prove image separation
in this selected run.

## One bounded run and first mismatch

One Verilator build and one short simulation returned zero. The exact argv,
per-call elapsed time, stdout/stderr SHA-256, selected source hashes, and raw
trace are preserved under `/tmp/p1b-ibex-fixed2-run-1213`. Build took 8.600 s;
simulation took 0.005 s; total scratch was 5,034,082 bytes. The generic
validator reported `pass` as **signature smoke only**. The initial focused
pytest failed on its stronger full-trace monitor: the continuing JAL fetch
had a CORE request at cycle 596 still pending when the 600 half-cycle
simulation stopped. That is a bounded-run termination, not an observed early
withdrawal or unsolicited ACK. The first-run `checkpoint.json` and raw calls
were retained unchanged.

Source-only replay of those raw calls, saved as `saved-replay.json`, checked
every completed CORE response through cycle 594 (97 completions) and both DATA
responses (cycles 38 and 46). Each completed request has sampled edges at
`N`, `N+2`, `N+4`, with ACK values `0,0,1` and stable request fields. DATA
read edges were 34/36/38 and DATA write edges were 42/44/46. The DATA monitor
and two independently emitted accepted-event records agree exactly, with no
extra DATA request, ACK, or signature write. The final test now classifies
the terminal CORE tail separately and checks the completed CORE prefix and
full DATA trace; it was syntax checked and source-preflight checked, but its
final version was **not rerun through HDL** under the one-run budget.

The remaining P1-B acceptance needs other selected topology, delay, mask,
width, and strict-profile evidence. The terminal CORE tail prevents claiming
that every request in this finite timed run completed.
