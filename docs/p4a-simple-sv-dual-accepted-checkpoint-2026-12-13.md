# Generated simple SV AXI4 Dual accepted-handshake checkpoint

Foundation `7ac8c0d`. This bounded public generation path selects
`accepted_handshake_opt_in=true` only for an authored SV AXI Dual interface.
The selected output forwards the option to both simple adapters, removes both
terminal `.WB_ACK` commas, and binds the ten core and ten DATA feedback inputs
through exact named 32-bit data, 4-bit ID, 2-bit response and scalar widths.
Wrong bus, partial metadata, non-Boolean, unselected, overlay/typed, missing,
wrong-direction, wrong-width and aliased feedback cases fail before staging.
Omitted and explicit-false wrappers remain byte-identical to this foundation.
The previous generated SV Single true route remains selected independently.

The generated fixture uses one synthetic Processor with a core AW-before-W
write and independent DATA read. Its two Wishbone sinks delay ACK separately,
check stable address/data/strobe and exactly one request/ACK per role, and hold
B and R responses. The test checks one accepted core AW/W/B and one DATA AR/R,
including the core BID and DATA RID. The sink rejects a Wishbone launch before
the matching sampled AXI handshakes. This is one 32-bit Dual profile with
overlapping requests, not a full AXI4 or ISA result.

The first resource-gated `verilator --binary --timing -j 1` compile and short
simulation both returned zero. The focused pytest invocation then failed only
on a final *test assertion*: it expected a renamed Processor print marker,
while the unchanged borrowed Processor emitted its original marker. The saved
[first receipt](p4a-simple-sv-dual-accepted-first-2026-12-13.json), SHA-256
`c55867176977490259cc9c28b9ce67b7f50a516e25cc1b47ad19937ad22e356d`,
records the exact argv, source pins, compile/run output, 5.15 s compile,
396,864 KiB compile peak RSS and 917,056 final scratch bytes. No production or
generated source was changed after that result.

The coordinator authorized one targeted retry after only the final stdout
assertion changed. A source-only comparison showed identical generated core,
wrapper and bench SHA-256 in both attempts:
`9fc70ff46389e988bc2d44e538da0382bda90f7a878e7e43df8eb4e8c05a935b`,
`a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd`,
and `d8dceff6c2c1052c66d3f3d9ef2dce8ad6b5c221e7caba39c1bc10062487e4aa`.
The one retry passed its focused pytest, compile and simulation on the first
try in 5.07 s; the [retry receipt](p4a-simple-sv-dual-accepted-retry-2026-12-13.json),
SHA-256 `fd3e2dad62815bd315282f04617c7155fbff55d4b9bbfdcd4addf8157492dbf8`,
records 4.97 s compile, 400,020 KiB compile peak RSS and 917,192 final scratch
bytes. Both simulations printed the exact Processor and independent sink pass
markers and completed at 250 ns. Source-only replay checks both immutable
receipts without another HDL run.

This path does not qualify VHDL Dual generation, AXI burst/LAST, error/reset,
other widths, all masks/alignments, fairness or an external stale-ACK contract.
The frozen P4-A gate remains Open.
