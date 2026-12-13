# Selected generated simple SV AXI4 Dual crossed-direction checkpoint

Foundation `58a67ab`. This is one bounded generated-wrapper profile with
authored `accepted_handshake_opt_in=true` and two distinct simple adapters.
The core performs one read at `0x1040`; DATA performs one write at `0x2080`
with payload `0x89ABCDEF` and byte strobe `5`. The Processor checks core
RID `1`, read data `0x11223344`, DATA BID `2`, exact one core AR/R and one
DATA AW/W/B, plus held R/B responses. The independent Wishbone sinks require
the corresponding sampled AXI handshakes before their first requests, stable
fields while ACK is delayed, one request and one ACK per role, and overlap.
Each ACK is accepted only while its own role's request is asserted.

The focused source-only preflight pinned current `main.py`, generator,
template, adapter and the two borrowed fixture sources. It checked the
selected wrapper has two opt-in parameters and both terminal port comma
corrections, with exact source-bound feedback. The generated wrapper SHA-256
was `a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd`,
the same wrapper bytes as the earlier opposite-direction selected case.

The sole resource-gated `verilator --binary --timing -j 1` compile and short
run passed on the first attempt. The compile took 5.01 s at 402,024 KiB peak
RSS, the simulation returned zero at 250 ns, and the final scratch files
totaled 937,738 bytes. The Processor printed exactly one
`SIMPLE_AXI_DUAL_CROSSED_PROCESSOR_DONE` marker and the independent sinks
printed exactly one `SIMPLE_AXI_DUAL_CROSSED_SINK_PASS` marker. The exact
argv, SHA-256 pins, stdout/stderr, elapsed time and scratch sizes are saved
in the [raw receipt](p4a-simple-sv-dual-crossed-2026-12-13.json), SHA-256
`7796ae0b937e0ad469bdcec4b83593b45a417b28bce8b6aedbce72223087b11e`.
The pure preflight and saved-receipt replay pass without a second HDL run.

This result covers one crossed direction, address/data/mask and delayed-ACK
schedule. VHDL Dual generation, burst/LAST, error/reset, other widths,
broader masks/alignments, fairness, external stale-ACK identity and ISA
behavior remain unqualified. P4-A stays Open.
