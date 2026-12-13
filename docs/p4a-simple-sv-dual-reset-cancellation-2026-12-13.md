# Selected generated SV simple AXI4 Dual reset and cancellation checkpoint

## Fixture and source boundary

This is a generated, public-route `bus_type: AXI`, `memory_interface: Dual`,
`accepted_handshake_opt_in: true` fixture with authored
`axi4_capability_profile: simple32-id4-onebeat-okay-v1`. At foundation
`def1f43`, the profile field is present in the input but does not yet change
preflight or emitted behavior. The generated wrapper selects both 32-bit,
4-bit-ID `ACCEPTED_HANDSHAKE_OPT_IN` adapters. The test pins the adapter,
template, bus definitions, and inherited core-header helper. Both receipts
also save the exact `main.py`, renderer, config, core, wrapper, and bench hashes,
Verilator arguments, GNU Time metrics, and stdout/stderr.

The two independent Wishbone sinks present distinct CORE and DATA requests.
Before reset, CORE has a pending write at `0x1000` without ACK; DATA has a
completed read at `0x2000` whose AXI R response remains held with RREADY low.
After reset, a fresh CORE read at `0x3000` and DATA write at `0x4000` receive
separate delayed ACKs and responses. The sampled AXI counts are old
AW/W/AR `1/1/1` and fresh AR/AW/W/R/B `1/1/1/1/1`. The Wishbone sinks sample
old CORE/DATA requests `5/2` times, old ACKs `0/1`, fresh CORE/DATA requests
`3/4` times, fresh ACKs `1/1`, and no unsolicited write. The test checks held
response data and IDs, both resets, response consumption, and zero stale
request/ACK/response during the reset gap.

## Two bounded executions

The [first raw receipt](p4a-simple-sv-dual-reset-receipt-2026-12-13.json)
records one successful compile and run, but its old CORE sink never scheduled
an ACK. It therefore tests adapter request cancellation and a held response,
**not cancellation of a sink's pending ACK**. Its bench hash is
`96104f258a82aa384d68c480931b866b0dffed94a8bd5258995f31296e90af90`.
The compile took 5.12 seconds at 398,920 KiB peak RSS; the run took under
0.01 seconds at 4,044 KiB peak RSS. Its final scratch size was 1,004,396 bytes.

The [corrected raw receipt](p4a-simple-sv-dual-reset-cancel-receipt-2026-12-13.json)
records a separately authorized second compile and run. The old CORE sink
schedules an ACK nine samples after first request, has four samples left at
reset, and clears its timer while reset is asserted. The test requires that
timer to remain zero and observes three idle post-reset cycles with no ACK or
Wishbone or AXI response before fresh traffic. Its bench hash is
`06eb6e76093b5e5ac4720c8b130641e78273d2fae5e57af292e4614141454c70`.
The compile took 5.07 seconds at 399,360 KiB peak RSS; the run took under
0.01 seconds at 4,116 KiB peak RSS. Its final scratch size was 1,003,155 bytes.
The focused corrected pytest invocation passed `1` test with one pure test
deselected; the pure source test passed separately. Both executions used one
`verilator --binary --timing --Wno-fatal -j 1` compile and one short run in
separate `/tmp` build roots. Their `MemAvailable` and `/tmp` free-space gates
passed the 12 GiB and 4 GiB thresholds.

The corrected result proves only reset cancellation with a cooperative sink
that cancels its own pending ACK. It does not identify or suppress arbitrary
late, untagged external ACKs after a new request. Profile enforcement,
generated VHDL parity, broader AXI4 protocol behavior, and P4-A closure remain
outside this fixture.
