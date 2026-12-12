# Selected public simple SV AXI4 core-only checkpoint

Foundation `d5e35db`. An authored `accepted_handshake_opt_in: true` in the
selected `interface` now selects only generated SystemVerilog `bus_type: AXI`,
`memory_interface: Single`. The flag must be a JSON Boolean with complete
interface metadata; wrong bus, Dual, VHDL, VHDL-to-SV override, misplaced or
ambiguous metadata, and overlay/typed routes fail closed. Omission and
explicit false emit identical wrapper bytes in the focused fixture.

The true route requires the Processor's ten AXI feedback inputs to have
exact names, input direction, one-to-one authored mappings, and resolved
1/2/4/32-bit widths. The true generated instance forwards
`ACCEPTED_HANDSHAKE_OPT_IN=1` and removes the simple SV adapter's terminal
WB_ACK port comma. The legacy template bytes remain unchanged.

One generated wrapper with a synthetic Processor and independent delayed-ACK
Wishbone sink compiled and ran on the first Verilator `-j1` attempt. It
accepted AW at cycle 2 and W at 8, then issued the write WB request at 9;
ACK arrived at 12 and B held through READY-low until cycle 23. AR was
accepted at 24, read WB request arrived at 25, ACK at 28, and R held until
cycle 38. Final counts were one AW, W, AR, B, and R; two WB requests and two
ACKs, with exact address/data/strobe checks in the sink. The compile took
4.94 s, peak process RSS was 399,440 KiB, and scratch use was 903,377
bytes. The adjacent JSON receipt preserves exact argv, source/core/wrapper
hashes, first stdout/stderr and resource values. Pure output and adversarial
binding/preflight controls, Python syntax, and diff checks passed.

This is a selected 32-bit, 4-bit-ID, core-only generated fixture. Dual,
VHDL, burst/LAST, error response, reset, arbitration, broader source
bindings and full AXI4 support remain unqualified. P4-A remains Open.
