# P4-A VHDL AXI4-Lite opt-in write ordering, 2026-12-12

The test pins `internal/axi4lite_to_wishbone.vhd` to SHA-256 `5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b` before compilation. It instantiates the default-off `DECOUPLED_WRITE_OPT_IN` option with value `true`. The production adapter was not edited for this check.

One GHDL 6 VHDL-2008 analysis and elaboration compiled the pinned adapter and a synthetic AXI4-Lite master with an independent Wishbone sink. The same elaborated testbench ran twice, with `-gSCENARIO=1` for W-before-AW and `-gSCENARIO=2` for simultaneous AW/W. Each run had a 120 ns watchdog. The sink asserted ACK only after two falling-edge samples of a stable WB request. The focused command `python -m pytest -q tests/test_p4a_axi4lite_vhdl_write_ordering.py` passed (one test, two real simulator runs); `py_compile` and `git diff --check` passed.

Both runs observed exactly one acceptance of each AXI write channel. No WB request appeared while only W was accepted or before the simultaneous channels were captured. The opt-in adapter launched one WB write on the following rising edge with the captured address, data and strobe despite later changes to the input buses; those fields stayed stable until the independent ACK. Exactly one ACK was consumed. `BVALID` with OKAY stayed high across a BREADY-low edge and was consumed exactly once when BREADY rose. The master held both VALIDs after initial acceptance to check that they did not cause duplicate handshakes.

This is bounded synthetic ordering evidence for the VHDL opt-in path. It does not qualify error responses, concurrent read/write channels, reset during a partial transfer, other widths, production selection, CFG-02 or full AXI4-Lite/P4-A support.
