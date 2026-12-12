# P4-A AXI4-Lite SV bounded write option — 2026-12-12

## Source pins and change

`internal/axi4lite_to_wishbone.sv` original SHA-256: `0e890b1a3fa3211b8075834c4b85b132c8d59c4d680b7f471f31131ffff5522b`. Edited SHA-256: `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a`. This is a default-off SV-only correction following the accepted source audit `8847a79` and independent negative probe `ebceec0`. The `DECOUPLED_WRITE_OPT_IN` parameter defaults to zero and selects the original state machine, whose body is unchanged. The option separately accepts and registers AW and W, starts WB only when both have arrived, holds the registered WB request through ACK, and holds BVALID/BRESP until BREADY. Its serial read path holds RVALID/RDATA/RRESP until RREADY.

## Focused evidence

`pytest -q tests/test_p4a_axi4lite_write_optin.py`: one Verilator `--binary --timing` compile and two bounded runs, passing. The default-selection run observes the same first mismatch as `ebceec0`: WB starts on the AW-only edge with sentinel data `deadbeef` and strobe `1`, retains them after W accepts `12345678/e`, and loses BVALID while BREADY is low. The opt-in run has an independent WB sink that ACKs only after two stable visible request samples. It asserts no WB launch at AW-only acceptance, exact captured address/data/strobe at W acceptance, stable request through the delayed ACK, one write completion, BVALID/BRESP hold and consume, then one read completion with RVALID/RDATA/RRESP hold and consume. `python -m py_compile tests/test_p4a_axi4lite_write_optin.py` and `git diff --check` also pass.

## Boundary

The exercised write ordering is AW then W. W before AW, simultaneous AW/W, simultaneous read/write arrivals, back-to-back traffic, reset during a partial request or response, errors, widths beyond 32 bits, and varied WB timing remain unexercised. The option serializes requests and gives write arrivals priority over AR; this is a bounded design choice, not a concurrency qualification. The VHDL adapter and upstream source are unchanged. This evidence does not establish full AXI4-Lite qualification, P4-A closure, or any change to the frozen 13-row denominator. Supervisor review remains necessary before any wider use.
