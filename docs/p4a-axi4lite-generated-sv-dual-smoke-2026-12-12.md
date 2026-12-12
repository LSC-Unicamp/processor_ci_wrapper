# P4-A/P2-B generated SV AXI4-Lite dual-memory smoke, 2026-12-12

This bounded check ran in child worktree `wrapper-p4a-generated-sv-dual` at accepted foundation `4e0e5b05fa62746698ef48e3a9f6ac2eea4da071`. Its probe is `tests/test_p4a_axi4lite_generated_sv_dual_smoke.py`. It pins SHA-256 of `main.py` (`f191fed397ab2dfbc42d2d11f439cd996f4dc772253eb488850bcb69f6153d13`), `core/make_wrapper.py` (`f33b60709199e9c34adbdccc642695a6474e025e35114fa0c0ca354e14e2bbbb`), `core/bus_defines.py` (`8c373efb37667bb374631585dfe73664f83e71fc146bf787fd2a5300f4bb2e67`), `templates/wrapper_sv.j2` (`4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3`), and `internal/axi4lite_to_wishbone.sv` (`b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a`).

The fixture authors a synthetic 32-bit SystemVerilog processor with idle core and data AXI-Lite channels. Its fixed config selects `interface.bus_type="AXI-Lite"`, `memory_interface="Dual"`, and explicit identity connections for all 19 core and 19 data channel signals. It calls public `main.build_wrapper`, including actual `generate_instance` and `generate_wrapper` rendering. Only HDL preprocessing is supplied the authored processor header, and built-in validation is mocked so this probe controls the one compile attempt.

The emitted `processorci_top` defines `ENABLE_SECOND_MEMORY` and contains exactly one `u_AXI4Lite_to_Wishbone` and one `u_data_AXI4Lite_to_Wishbone`. Both parameter associations set `ADDR_WIDTH(32)` and `DATA_WIDTH(32)` and omit `DECOUPLED_WRITE_OPT_IN`. The pinned adapter declares that parameter with default `0`, so both instances select the legacy branch. These assertions completed before compilation.

Preflight passed: `/proc/meminfo` reported `MemAvailable: 25324344 kB` (about 24.1 GiB), and `/tmp` had `16156712960` bytes free. The isolated `/tmp` attempt used Verilator 5.054 with `--binary --timing --Wno-fatal -j 1 -DSIMULATION --top-module tb`, a 90-second compile timeout, and `/usr/bin/time` for peak process RSS. One compile exited 1; peak process RSS was **12,868 KiB**, and scratch usage before cleanup was **14,635 bytes**. No simulation run occurred.

The exact first Verilator diagnostic was:

```text
%Error: /tmp/p4a-generated-dual-0gpx_6od/output/fixture.sv:300:1: Mixing positional and .*/named instantiation connection (IEEE 1800-2023 23.3.2)
  300 | );
      | ^
```

The data adapter string in `core/bus_defines.py` ends `.wb_err_i (0),` before `);`, causing this generated syntax error. Verilator also reported a nonfatal `TIMESCALEMOD` warning for the testbench. The focused pytest fails at its compile-success assertion and preserves the diagnostic and measurements; no production source was edited and the compile was not repeated.

This check establishes the emitted dual-memory topology and default parameter selection, plus this compile blocker. An idle smoke cannot qualify AXI4-Lite protocol behavior or dual-memory behavior. It does not establish opt-in or default behavior beyond the emitted parameter selection, production job selection, or P2-B/P4-A closure.
