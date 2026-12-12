# P4-A public SV core opt-in stimulus checkpoint

Starting Wrapper foundation: `83df219`. This is one synthetic, generated, SV core-only AXI4-Lite opt-in fixture. The frozen ledger retains 13 functional rows, P2-B and P4-A Open, and the F03x simulation-only disposition. No production source or ledger was changed.

## Source diagnosis

The emitted `processorci_top` assigns `clk_core = sys_clk` and `rst_core = ~rst_n`; its `fixture_core Processor` connects `.clk_i(clk_core)` and `.rst_ni(~rst_core)`. The bench drives `rst_n` high at 2 ns, before the first rising edge. The source clock and active-low reset polarity therefore match the bench. The source schedules `AWVALID` from `cycles >= 1` until `aw_done`, and `aw_done` can set only on `AWVALID && AWREADY` at `posedge clk_i`.

The actual generated Processor connection from the authored bare-identifier map is `.AWREADY(0)`, while the adapter's `AWREADY` wire is high at the first acceptance. The same `generate_instance` input fallback applies to other adapter-driven processor inputs. Thus the adapter accepted the first AW, but the synthetic source never saw its READY and kept VALID high. The [earlier diagnostic](p4a-axi4lite-public-sv-core-aw-diagnostic-2026-12-12.md) remains a failed attempt: AW at cycle 2, W at 8, WB at 9, held B at 14, and a second AW at 23. The second AW was a valid-ready transfer from a source whose READY was tied off in the generated binding; it does not establish an adapter duplication defect.

The focused test now checks generated Processor clock, reset, and all eight adapter-driven input associations before compiling. It keeps the original valid-held-until-accepted source schedule, independent delayed WB sink, exact parameter-1 instance checks, event counts, and held B proof. The first generated-binding mismatch on the unchanged authored map is `AWREADY`: expected `.AWREADY(AWREADY)`, emitted `.AWREADY(0)`.

## One resource-gated compile attempt

At launch, `MemAvailable` was 26,425,504 KiB and `/tmp` had 16,153,579,520 bytes free. The five source SHA-256 pins in the test matched: `main.py` `80059df99177de37dd865ebc52c6c51a1104765039ed4e4843694ac9407c2975`, `core/make_wrapper.py` `d2edf981cae52aa1c849aaaa160f1593e0c4f0e8fd61153015f54b6924d9962b`, `core/bus_defines.py` `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5`, `templates/wrapper_sv.j2` `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3`, and `internal/axi4lite_to_wishbone.sv` `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a`.

The only focused pytest command was:

```sh
python -m pytest -q -s --basetemp=/tmp/p4a-public-sv-core-stimulus-task_d51f8b92e794 tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py
```

That attempt temporarily used parenthesized adapter signals in the authored fixture connections. The exact compile command, run from `/tmp/p4a-public-sv-optin-znqvr_9b`, was:

```sh
/usr/bin/time -f %M -o /tmp/p4a-public-sv-optin-znqvr_9b/peak-rss-kib.txt /usr/bin/verilator --binary --timing --Wno-fatal -j 1 -DSIMULATION --top-module tb --Mdir /tmp/p4a-public-sv-optin-znqvr_9b/obj /tmp/p4a-public-sv-optin-znqvr_9b/tb.sv /tmp/p4a-public-sv-optin-znqvr_9b/output/fixture.sv /tmp/p4a-public-sv-optin-znqvr_9b/source/fixture_core.sv /home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-public-optin-stimulus/internal/axi4lite_to_wishbone.sv
```

Verilator exited 1 before producing a binary: the first error was duplicate declaration of `AWREADY` at generated wrapper line 205, previously declared at line 184. Seven more duplicate declarations followed for `WREADY`, `BRESP`, `BVALID`, `ARREADY`, `RDATA`, `RRESP`, and `RVALID`. Peak compile process RSS was 13,112 KiB; scratch files measured 13,768 bytes. No simulation ran. The temporary expression mapping was removed after this failure, and the original authored map remains with an early binding assertion. No second compile or run was attempted.

This checkpoint does not qualify public opt-in runtime behavior or general AXI4 support. A production binding change outside this task's file ownership is needed before the fixture can exercise the adapter with a processor that observes READY and response signals.
