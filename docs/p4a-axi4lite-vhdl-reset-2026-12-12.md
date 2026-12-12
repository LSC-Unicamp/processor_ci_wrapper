# P4-A VHDL AXI4-Lite opt-in reset checkpoint, 2026-12-12

The focused test pins `internal/axi4lite_to_wishbone.vhd` at SHA-256 `5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b` before invoking GHDL 6.0.0 with VHDL 2008. It selects `DECOUPLED_WRITE_OPT_IN=true` in a synthetic AXI4-Lite master and independent Wishbone sink. The sink observes exact request fields and returns ACK after two stable falling-edge samples; the test never edits the adapter.

One GHDL analysis and one elaboration produced the testbench, followed by exactly two short scenario runs. The focused `python -m pytest -q tests/test_p4a_axi4lite_vhdl_reset.py` passed (one test, two real runs); `python -m py_compile` and whitespace checks passed. Each run has a 190 ns watchdog.

Scenario 1 accepted only AW, reset asynchronously before W, then accepted only W and reset again before AW. Neither partial channel state launched a Wishbone request or B response. A later distinct AW/W pair launched the exact saved address, data and strobe, received one delayed ACK and one B response held while BREADY was low, then consumed it once.

Scenario 2 accepted AW/W and launched one Wishbone request. Reset asserted after its first sink sample and before ACK; the request and BVALID cleared. The sink then supplied a late ACK for two post-reset rising edges while no request was active. Neither edge produced a qualified completion or B response. A distinct fresh AW/W pair launched one stable Wishbone write, received the sole qualified ACK and one B response held until BREADY, then consumed it once.

This is a finite synthetic reset check for the VHDL opt-in path. It does not establish every reset phase, simultaneous read/write behavior, error responses during reset, other widths, production selection, CFG-02, or full AXI4-Lite/P4-A qualification.
