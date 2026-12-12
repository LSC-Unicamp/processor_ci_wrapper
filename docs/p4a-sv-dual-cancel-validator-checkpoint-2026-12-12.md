# Selected SV dual bundled-sink validator checkpoint

Foundation `b359318f17b358f5eebea84d1f1c40aeb5181c92`. The exact generated
fixture, source hashes, compile and run argv, process time/RSS, scratch sizes,
and accepted Wishbone edges are in the adjacent JSON receipt. This is a
selected, 32-bit AXI4-Lite Dual fixture using both bundled Memory responders
with `ACK_DELAY_CYCLES=3`.

The public generated wrapper passed the real validator compile and short run.
The DATA role completed one write at byte address `0x3c`, select `0xf`, data
`0x00000005`, and the CORE role completed one distinct write at `0x40`, select
`0xe`, data `0x12345678`. Both ACK edges occurred at cycle 12. The DATA write
matched the validator's signature monitor. The validator returned `pass` and
`smoke_only=true`: this checks generated wiring and two delayed responder
completions, not a general AXI4-Lite protocol or reset cancellation proof.
The earlier direct Memory reset-pulse adversary remains separate evidence.

The selected validator now rejects caller flags naming
`WRAPPER_SV_DUAL_CANCEL_SINK`, response files, caller include flags, and
selected source text that names that macro or includes an unaudited header.
Only a positive numeric bundled Memory ACK delay define is admitted among
caller extra flags. The generated wrapper's exact
`` `ifndef SIMULATION``-guarded `processor_ci_defines.vh` include is excluded
because this validator supplies `-DSIMULATION`; any other selected include
fails closed. Ordinary omitted/false validation keeps its previous flag and
generated-output behavior. A prior selected source can otherwise define a
macro visible to the subsequently compiled verification top; this guard keeps
that route outside the pinned contract.

The focused new pure rejection test passed. The one focused executable case
passed in 5.08 s; compile wall time was 4.98 s with peak process RSS 347,428
KiB and 1,243,858 scratch bytes, followed by a 0.00 s run with 4,380 KiB
peak RSS and 1,260,498 cumulative scratch bytes. Two historical tests in
`test_p4a_sv_dual_cancel_sink.py` stop at their old `core/hdl_process.py` hash
pin after this production edit; their semantic oracles were not changed and
need a separate source-pin requalification.

This contract covers a generated fixture with no caller includes and only
the admitted delay flag. External responders, transitive source includes,
broader generated cores, cancellation after a fresh request, and P2-B/P4-A
closure remain open.
