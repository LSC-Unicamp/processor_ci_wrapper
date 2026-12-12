# P4-A VHDL AXI4-Lite simultaneous arrival check

The focused fixture `tests/test_p4a_axi4lite_vhdl_arrival_order.py` pins
`internal/axi4lite_to_wishbone.vhd` at SHA-256
`5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b`.
It selects `DECOUPLED_WRITE_OPT_IN=true` with 32-bit data and presents AWVALID,
WVALID, and ARVALID together. ARVALID stays high until its actual handshake.
The fixture checks that the VHDL adapter captures AW/W on the first rising
edge, launches the write on the next edge, and blocks AR through the write
and the B response while BREADY is low.

An independent Wishbone sink waits for two stable falling-edge samples before
each ACK. The required first request is a write to `0x1000`, data
`0xA1B2C3D4`, byte select `0xD`; the second is a read from `0x2000` returning
`0xC0FFEE12`. Edge monitors count AW, W, AR, B, R, and qualified ACK events.
The assertions require one of each AXI handshake, two ordered stable WB
requests and ACKs, B/R retention under READY backpressure, and no later
duplicate event. A 180 ns watchdog bounds the run.

The run budget is one GHDL 6 VHDL-2008 analysis, one elaboration, and one
short simulation. On 2026-12-12, `python3 -m pytest -q
tests/test_p4a_axi4lite_vhdl_arrival_order.py` passed 1/1 with exactly those
three GHDL invocations. `py_compile` and whitespace checks passed. The run
reported `VHDL_ARRIVAL_PASS requests=2 acks=2 aw=1 w=1 ar=1 b=1 r=1`.

This fixture checks one selected arrival ordering and one
delayed-ACK profile. It does not qualify other traffic, errors, reset, wider
data, production selection, or full AXI4-Lite support. P4-A remains Open.
