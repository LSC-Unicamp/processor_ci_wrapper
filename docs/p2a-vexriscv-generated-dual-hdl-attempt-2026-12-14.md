# Fixed generated Vex Dual HDL attempt

Foundation: accepted Wrapper `d32a06f`. This was one bounded compile and run of the fixed, simulation-only `processorci_top` candidate from `core/vexriscv_dual_selected_renderer.py`. The test used the pinned original VexRiscv source and corrected `word30` endpoint. It did not select a public generated Wrapper route.

## Inputs and run

The test checked the current source bytes before and after the run: VexRiscv config `0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6`, original top `465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f` at checkout `2130484fe93c04edc0f17a4991108fdef9db89b3`, saved 27-port observation `7b4ce264ffa7273e4cf5e9b69d9499a289cdb3dc6d6eb8f09e262c7e99599884`, corrected endpoint `d9fab606790b222f9716f1dfbf431799cfeebe604292a9c2715199f986c01a12`, renderer `6b429630353e42ed56c64f81a486113bd2b1d96937c06c9fbcfdd0a4bebd5051`, and prior independent-sink fixture `17dda5fc88640389ac4851c9d0fc051e38481d4e9472fefb85788548e4d2e689`. `/usr/bin/verilator` was pinned to `d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`.

The renderer's own complete Processor and two-endpoint association receipt passed before compiling. The test replaced the prior fixture's direct CPU and endpoint instances with one generated wrapper instance, while retaining the independent three-sample delayed sinks and first-line address, CTI, NOP, and execution checks. Generated `processorci_top.sv` SHA-256 was `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`; transformed `tb.sv` SHA-256 was `39be850c8ca0645df8a110b499fdc26c1e519e96e217c8e299e066452289a28e`.

Preflight found `MemAvailable=14,857,336 KiB` and `/tmp` free `6,673,125,376` bytes, above the 12 GiB and 4 GiB launch gates. The sole focused command was:

```text
python -m pytest -q tests/test_p2a_vexriscv_generated_dual_hdl.py::test_pinned_generated_vexriscv_instruction_burst --basetemp=/tmp/wrapper-p2a-vex-generated-run-d32a06f/pytest
```

The test invoked `/usr/bin/verilator --binary --timing -j 1 -Wno-fatal --top-module tb --Mdir /tmp/wrapper-p2a-vex-generated-run-d32a06f/pytest/test_pinned_generated_vexriscv0/obj` with, in order, `tb.sv`, `processorci_top.sv`, the pinned VexRiscv source and endpoint. The compile succeeded with warnings, including timescale and original-top `UNOPTPUBLIC`; it invoked `Vtb` once. GNU Time measured 6.61 seconds wall and 398,544 KiB peak process RSS for pytest and descendants. The run root occupied 1,517,675 bytes. Compile and simulator stdout/stderr, argv, and generated files remain under `/tmp/wrapper-p2a-vex-generated-run-d32a06f/pytest/test_pinned_generated_vexriscv0/`.

## First mismatch and disposition

The simulator printed `VEX_CACHE_LINE_PASS i_req=8 i_sink_ack=8 cpu_ack=8 execute=1 d_req=0 d_ack=0`. It then printed `%Fatal: tb.sv:170: cache-line/execute incomplete within 500 cycles; i_req=8 i_ack=8 cpu_ack=8 execute=1 d_req=0`. The inherited bench executed its post-loop watchdog after `$finish`; Verilator nevertheless returned zero, and the initial pytest check reported `1 passed`. This is a **harness false positive**, not a clean HDL qualification. The first mismatch is testbench control flow after a printed pass marker, rather than an observed bus mismatch.

After the one authorized run, the test gained a fail-closed assertion rejecting `%Fatal` anywhere in simulator output. That assertion and the recorded generated HDL were not rerun. A separate bounded retry should terminate the bench block immediately after `$finish`, retain this first diagnostic, and rerun one focused compile/simulation to obtain a clean result. This checkpoint claims neither completed generated-wrapper qualification nor data traffic, public selection, broad burst/error behavior, physical RAM, or P2-A closure.
