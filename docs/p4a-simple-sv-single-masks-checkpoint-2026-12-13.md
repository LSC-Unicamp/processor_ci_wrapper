# Selected SV Single one-hot mask and consecutive-request checkpoint

This bounded public generated-wrapper fixture authored `bus_type=AXI`,
`memory_interface=Single`, `accepted_handshake_opt_in=true`, and the exact
`simple32-id4-onebeat-okay-v1` capability profile. It uses a synthetic
Processor with exact 32-bit data/address and 4-bit ID ports and the selected
simple AXI4 adapter. The test pins `main.py`, the renderer, adapter, template,
and inherited Processor-header helper. Its [raw receipt](p4a-simple-sv-single-masks-receipt-2026-12-13.json)
pins generated config/core/wrapper/bench hashes, effective Verilator argv,
stdout/stderr, elapsed times, peak process RSS, and scratch usage.

The Processor accepted two consecutive writes at aligned addresses `0x1000`
and `0x2000`, with distinct data and one-hot WSTRB values `0x1` and `0x8`,
then one read at `0x3000`. An independent Wishbone sink checked each write's
address, data, select mask, and stable request fields across three samples
before its delayed ACK. The sink checked the read address and direction but
made no assertion about read WB_SEL, which the adapter retains from the prior
write. The Processor checked response IDs, OKAY status, and returned read data.
The sole resource-gated `verilator -j 1` compile and short run passed first
try: AW/W/B counts `2/2/2`, AR/R counts `1/1`, Wishbone requests/ACKs `3/3`,
and zero unsolicited writes. The run finished at 407 ns. Compile/run peak RSS
was 399,396/4,364 KiB, elapsed time 5.13/<0.01 s, and final scratch size
889,304 bytes. The 12 GiB MemAvailable and 4 GiB `/tmp` free launch gates
passed. Source-only rendering, receipt replay, syntax, and diff checks passed.

This demonstrates two selected 32-bit byte lanes and one consecutive write,
write, read schedule. It does not establish all masks, unaligned addressing,
general arbitration or reset behavior, burst/error channels, default legacy
behavior, or full AXI4. P4-A remains Open under the frozen 13-ID policy.
