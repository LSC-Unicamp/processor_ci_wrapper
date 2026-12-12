# P4-A public SV core opt-in AW diagnostic

This field-level diagnostic is based on accepted Wrapper foundation `b48986a` and follows the inconclusive [public runtime retry](p4a-axi4lite-public-sv-core-optin-runtime-retry-2026-12-12.md). The sole test edit adds `$display` at AW acceptance and the first W, WB, and B events. It leaves the synthetic processor, generated-wrapper selection, assertions, and stop conditions unchanged. No production source changed.

## Preflight and one run

Before the run, `/proc/meminfo` reported `MemAvailable: 25263544 kB` (at least 12 GiB required), and `/tmp` had `16153583616` bytes free (at least 4 GiB required). The focused command was:

```sh
python -m pytest -q -s --basetemp=/tmp/p4a-public-sv-aw-diagnostic-task_0cff47883040 tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py
```

This was the only pytest invocation. It selected one test, generated the public SV core-only wrapper with `decoupled_write_opt_in: true`, completed one `-j1` Verilator compile, then ran the short simulation. The compile and run stayed within the existing 90-second cap. Pytest exited 1 with `1 failed in 5.15s`. Peak compile process RSS was `399528 KiB`; scratch files measured `876380` bytes. The isolated temporary simulation directory was `/tmp/p4a-public-sv-optin-u8nehgwd` and was removed by the test.

## Printed event order and first failure

```text
DIAG_AW cycle=2 aw_count=1 w_count=0 AWVALID=1 AWREADY=1 WVALID=0 WREADY=1 core_cyc=0 core_stb=0 BVALID=0 BREADY=0 aw_done=0 core_cycles=1
DIAG_W cycle=8 aw_count=1 w_count=1 AWVALID=1 AWREADY=0 WVALID=1 WREADY=1 core_cyc=0 core_stb=0 BVALID=0 BREADY=0 aw_done=0 core_cycles=7
DIAG_WB cycle=9 aw_count=1 w_count=1 AWVALID=1 AWREADY=0 WVALID=1 WREADY=0 core_cyc=1 core_stb=1 BVALID=0 BREADY=0 aw_done=0 core_cycles=8
DIAG_B cycle=14 aw_count=1 w_count=1 AWVALID=1 AWREADY=0 WVALID=1 WREADY=0 core_cyc=0 core_stb=0 BVALID=1 BREADY=0 aw_done=0 core_cycles=13
DIAG_AW cycle=23 aw_count=2 w_count=1 AWVALID=1 AWREADY=1 WVALID=1 WREADY=1 core_cyc=0 core_stb=0 BVALID=0 BREADY=1 aw_done=0 core_cycles=22
[227000] %Fatal: tb.sv:28: Assertion failed in tb: AW acceptance or pre-W request mismatch
%Error: /tmp/p4a-public-sv-optin-u8nehgwd/tb.sv:28: Verilog $stop
Aborting...
```

At the failing AW event, `aw_count != 1` is true because `aw_count=2`. `w_count != 0` is also true because the W event occurred at cycle 8, while `core_cyc` and `core_stb` are both false. The observed sequence is a second AW handshake after the first AW, W, WB request, and first B response. Thus the field-level classification is **duplicate AW acceptance**, with the nonzero W count also contributing to the compound assertion. The first AW event had no pre-W WB request. The processor's sampled `aw_done` remained zero at every printed event, but this run does not establish why; no RTL or testbench behavior was changed to investigate it.

This result is limited to this one generated SV core-only opt-in profile and this first failure. It does not establish broader protocol behavior or P4-A closure.
