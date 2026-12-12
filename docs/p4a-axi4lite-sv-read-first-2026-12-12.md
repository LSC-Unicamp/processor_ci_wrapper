# P4-A SV AXI4-Lite read-first ordering check

The focused fixture `tests/test_p4a_axi4lite_sv_read_first.py` pins
`internal/axi4lite_to_wishbone.sv` at SHA-256
`b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a`
and selects `DECOUPLED_WRITE_OPT_IN=1` with 32-bit data. It presents AR
alone first, then holds AW/W valid while the read and its response remain
outstanding. An independent Wishbone sink ACKs each stable request after
two falling-edge samples.

The frozen order is a read at `0x2000` returning `0xC0FFEE12`, followed
by a captured write at `0x1000` with data `0xA1B2C3D4` and select `0xD`.
The fixture checks that AW/W are not accepted during the read request or
while RVALID is held with RREADY low; after the read response is consumed,
AW/W are accepted once. It checks both WB requests remain stable until
their respective ACKs, BVALID stays high with BREADY low, and no extra
request, ACK, or response appears. The final marker reports two requests,
two ACKs, and one handshake each on AW, W, AR, B, and R.

On 2026-12-12, `python3 -m pytest -q
tests/test_p4a_axi4lite_sv_read_first.py` passed 1/1 with one Verilator
build and one short run. The source pin was checked before and after the
run. Syntax and whitespace checks passed.

This qualifies only one selected read-first arrival and delayed-ACK
profile. It does not prove fairness under repeated arrivals, independent
concurrent completion, other errors, reset phases, widths, production
selection, or full AXI4-Lite support. P4-A remains Open.
