# P4-A simple SV AXI4 held-read response

The focused fixture `tests/test_p4a_simple_axi4_sv_read_hold.py` pins
`internal/axi4_to_wishbone.sv` at SHA-256
`4fc2bf8117c14e8395cb50b487951682929d3f463fd3c9fac8900405a5e0d46a`.
It instantiates the existing `axi4_to_wishbone_simple` with 32-bit data
and an independent WB read sink. The sink waits for two stable falling-edge
samples, returns `WB_RDATA=0x11223344` with one qualified ACK, then
changes WB_RDATA to `0xDEADBEEF` when the request drops. AXI_RREADY stays
low while AXI_RVALID is high.

One Verilator build and one short run passed on 2026-12-12. The request
address was `0x2000`, the monitor counted one request and one ACK, and
AXI_RDATA retained the ACK value `0x11223344` for the held response
despite the later WB value. The response carried ID `3`, success code,
and retired once after RREADY rose. The run reported
`SV_SIMPLE_AXI_READ_HOLD_PASS expected=0x11223344 actual=0x11223344 requests=1 acks=1`.

An initial pytest invocation stopped at the SHA preflight because the
source hash copied from the earlier simple-adapter audit omitted bytes;
it invoked no Verilator process. The audit pin and fixture pin were
corrected from `sha256sum` before the sole build and run. Syntax and
whitespace checks passed.

This pairs with the selected VHDL default-off latch evidence
(`7de341f`) at the read-response data field. It is one one-beat synthetic
read only. It does not qualify the simple adapter's READY/VALID handshake
semantics, independent AW/W arrival, bursts, error mapping, generated
bindings, or full AXI4 support. P4-A remains Open.
