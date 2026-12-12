# P4-A/P2-B generated SV AXI4-Lite legacy behavior probe, 2026-12-12

This bounded probe uses child worktree foundation `5ccf9a5` and owns only `tests/test_p4a_axi4lite_generated_sv_legacy_behavior.py` and this note. The test pins SHA-256 of `main.py` (`f191fed397ab2dfbc42d2d11f439cd996f4dc772253eb488850bcb69f6153d13`), `core/make_wrapper.py` (`f33b60709199e9c34adbdccc642695a6474e025e35114fa0c0ca354e14e2bbbb`), `core/bus_defines.py` (`e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5`), `templates/wrapper_sv.j2` (`4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3`), and `internal/axi4lite_to_wishbone.sv` (`b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a`).

The fixture calls public `main.build_wrapper` for a 32-bit SV AXI-Lite, single-memory processor. Every AXI-Lite channel has an authored connection. HDL preprocessing supplies the authored synthetic source header, and built-in validation is mocked so the probe controls the sole Verilator invocation. The generated wrapper has one core adapter with `ADDR_WIDTH(32)` and `DATA_WIDTH(32)`. Its parameter association omits `DECOUPLED_WRITE_OPT_IN`, and the pinned adapter declares its default as `0`. The resulting generated instance therefore selects the legacy branch.

The synthetic processor presents AW before W. The bench monitors the generated wrapper's actual AW/W/B signals and its exposed Wishbone address, data, select, write, cycle, strobe, and ACK pins. An independent sink holds the observed Wishbone request, then ACKs only after W acceptance and at least eight falling-edge samples. The chosen negative boundary is **WB write launch before W acceptance**, with WVALID low at launch. This is a precise observed ordering failure for the generated legacy branch; it does not depend on the later response behavior.

Fresh test preflight passed `MemAvailable >= 12 GiB` and `/tmp` free `>= 4 GiB`. The isolated `/tmp` invocation used Verilator 5.054 with `--binary --timing --Wno-fatal -j 1 -DSIMULATION --top-module tb` and a 90-second compile cap. One compile succeeded, with peak compile process RSS **397,956 KiB** and **843,420 scratch bytes** measured after compilation, before the run and temporary-root cleanup. One short run produced this exact event sequence:

```text
EVENT AW_ACCEPT cycle=2 addr=00001040
EVENT WB_LAUNCH cycle=3 addr=00001040 data=a1b2c3d4 sel=d
EVENT W_ACCEPT cycle=8 data=a1b2c3d4 strb=d
EVENT WB_ACK cycle=10
EVENT BVALID cycle=11
```

The first run exited 1 after those observations. Its first diagnostic was:

```text
[117000] %Fatal: tb.sv:23: Assertion failed in tb: duplicate AW acceptance
```

The initial bench continued beyond the selected boundary and asserted against an additional AW acceptance. The test was narrowed after that run to check the observed event ordering at the first BVALID and finish there. This final test revision was syntax checked but was **not rerun**, respecting the one compile and one run limit. The duplicate AW observation remains unclassified here; no further generated-wrapper behavior is inferred from it.

The evidence covers one generated 32-bit SV core-only legacy selection and one early Wishbone write launch. It does not establish general AXI4-Lite behavior, public opt-in selection, dual-memory behavior, or P4-A/P2-B milestone closure.
