# P4-A SV AXI4-Lite simultaneous arrival, 2026-12-12

The synthetic fixture pins `internal/axi4lite_to_wishbone.sv` at SHA-256 `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` and selects `DECOUPLED_WRITE_OPT_IN=1`, with 32-bit address and data. It uses a synthetic AXI4-Lite master and an independent Wishbone sink. The sink ACKs only after two falling-edge samples of stable request fields. Neither the adapter nor existing tests were changed.

AW, W, and AR arrive together. The master keeps ARVALID asserted until ARREADY causes an actual handshake. The first qualified WB request is a write to `0x1000` with data `0xA1B2C3D4` and strobe `0xD`; ARREADY remains low through the write request, delayed ACK, and BVALID while BREADY is low. After the single B response is consumed, ARREADY rises and the held read is accepted. The second qualified WB request reads `0x2000` and returns `0xC0FFEE12`. The read response stays valid while RREADY is low and is consumed once. The fixture counts one AW, W, and AR handshake, two WB requests and ACKs, one B and one R response consumption, and rejects changed request fields or premature ACK/response.

`python -m pytest -q tests/test_p4a_axi4lite_sv_arrival_order.py` passed with exactly one Verilator `--binary --timing` compile and one short run of the resulting executable. The run emitted `ARRIVAL_PASS requests=2 acks=2 aw=1 w=1 ar=1`. `py_compile` and whitespace checks passed. No prior compile or run failed.

This shows one selected write-first serialization of simultaneous arrivals. It does not establish independent concurrent read/write completion, fairness under repeated arrivals, other widths, errors, reset, VHDL behavior, production selection, CFG-02 or full AXI4-Lite/P4-A qualification.
