# P4-A SV AXI4-Lite opt-in error response, 2026-12-12

The focused test pins `internal/axi4lite_to_wishbone.sv` to SHA-256 `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` before compilation. It instantiates `DECOUPLED_WRITE_OPT_IN=1` with a synthetic AXI4-Lite master and independent Wishbone sink. The source and existing tests were unchanged.

One Verilator `--binary --timing` build compiled the adapter and testbench. The same executable ran exactly twice, with `+SCENARIO=1` for a write error and `+SCENARIO=2` for a read error. The sink waits for two falling-edge samples of stable request fields, then drives `wb_ack_i=1`, `wb_err_i=1`, and read data `0xCAFEBABE`. Each run has a 150 ns watchdog. `python -m pytest -q tests/test_p4a_axi4lite_sv_error_response.py` passed (one test, one compile, two short runs); `py_compile` and whitespace checks passed. No earlier compile or simulator attempt failed.

The write run accepted one AW and W, launched the captured address `0x1040`, data `0x12345678`, and strobe `0xA`, and held those Wishbone fields until ACK. No B response appeared before the ACK edge. One qualified ACK yielded `BRESP=2'b10` (`SLVERR`) with BVALID held for two BREADY-low edges, then consumed once. The read run accepted one AR and launched address `0x2080`; its one qualified ACK yielded `RRESP=2'b10`, `RDATA=0xCAFEBABE`, and RVALID held for two RREADY-low edges, then consumed once. The sink checked request stability and the monitor counted channel handshakes, qualified ACKs, and response consumptions.

This is a bounded synthetic error-response check for the SV opt-in path. It does not qualify broader AXI4-Lite error handling, concurrent traffic, reset, other widths, production selection, CFG-02, or P4-A closure.
