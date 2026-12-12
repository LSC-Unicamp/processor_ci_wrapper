# P4-A VHDL AXI4-Lite read-first ordering check

The focused fixture `tests/test_p4a_axi4lite_vhdl_read_first.py` pins
`internal/axi4lite_to_wishbone.vhd` at SHA-256
`5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b`
and selects `DECOUPLED_WRITE_OPT_IN=true` with 32-bit data. It presents
AR alone first, then holds AW/W valid while the read and its response
remain outstanding. An independent Wishbone sink waits for two stable
falling-edge samples before each ACK.

The expected order is a read at `0x2000` returning `0xC0FFEE12`, then a
captured write at `0x1000` with data `0xA1B2C3D4` and select `0xD`.
The fixture requires AW/W to remain unaccepted during the read request
and RREADY-low response. After R consumption, AW/W are captured once;
the VHDL adapter launches the write on the following rising edge.
Both WB requests must remain stable until their ACK, and BVALID must
remain asserted while BREADY is low. The final marker reports two
requests, two ACKs, and one handshake each on AW, W, AR, B and R, with
no late duplicate. A 180 ns watchdog bounds the run.

On 2026-12-12, `python3 -m pytest -q
tests/test_p4a_axi4lite_vhdl_read_first.py` passed 1/1 with one GHDL 6
VHDL-2008 analysis, one elaboration and one short simulation. The source
pin was checked before and after. Syntax and whitespace checks passed.

This covers one selected read-first arrival and delayed-ACK profile.
Repeated-arrival fairness, independent concurrent completion, other
errors, reset phases, widths, production selection and full AXI4-Lite
support remain unqualified. P4-A remains Open.
