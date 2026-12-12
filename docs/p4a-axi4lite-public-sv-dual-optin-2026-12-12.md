# Public SV AXI4-Lite dual-memory true opt-in checkpoint

Foundation: `41663a2a6b349ee08aba148daa64a03a7b950feb`. This is a fixed 32-bit, authored `AXI-Lite`/`Dual` selection. Only selected true output adds `DECOUPLED_WRITE_OPT_IN (1)` to both adapter instances and connects the data adapter clock/reset to `clk_core`/`~rst_core`. Omitted and explicit false dual output remain byte-identical in the pure public-route control. VHDL dual true remains rejected before source preparation; VHDL dual adapter declaration placement is outside this slice.

| Input | SHA-256 |
| --- | --- |
| `main.py` | `2481cc8ed10b6f4ed34c022dd9eaccbe8d01570fbd3345b0029991958e04a78d` |
| `core/make_wrapper.py` | `019060e4cc50e1805b339fe5c12012b883e6b1799a57a7cb1595c094cbee88dc` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `templates/wrapper_sv.j2` | `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3` |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` |

The selected route requires one exact Processor input port and one identity mapping for each of eight core and eight `DATA_` feedback nets, with resolved widths 1, 2 or 32 as appropriate. Missing, aliased, duplicated, wrong-direction and wrong-width cases fail before promotion. The two Wishbone roles remain distinct: core adapter to `core_*`, data adapter to `data_mem_*`.

The pure run passed **52 tests** with the existing VHDL generated-wrapper HDL case deselected. Python syntax and diff checks passed. Launch preflight for the one active SV job found 24,427,472 KiB MemAvailable and 15,677,560 KiB free in `/tmp`, above the 12 GiB and 4 GiB thresholds. `python -m pytest -q -s tests/test_p4a_axi4lite_public_sv_dual_active.py` passed **1 test** in 5.23 seconds. Its one Verilator `--binary --timing --Wno-fatal -j 1 -DSIMULATION --top-module tb` compile used peak process RSS **399,084 KiB** and its private root held **910,910 bytes** at completion.

The generated wrapper's synthetic Processor sent AW before W independently on both buses. Distinct independent sinks checked core write address `0x1040`, data `0x12345678`, strobe `0xE`, and data-memory write address `0x2080`, data `0x89ABCDEF`, strobe `0x5`; each ACK followed two stable falling-edge request samples. One Processor completion marker witnessed AW/W/B counts of 1/1/1 on each bus. A separate sink marker witnessed exactly one WB request and one ACK per bus, with no active request at the 250 ns bound. The test did not exercise reads, errors, reset interruption, response backpressure, variable widths, other topologies, or a real processor. P2-B and P4-A remain Open; F03x remains simulation-only.

Other generated-wrapper tests that pin `main.py` or `core/make_wrapper.py` need source-pin requalification after serial integration. This checkpoint does not reinterpret their earlier HDL evidence.
