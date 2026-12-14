# Public selected Vex Dual store/load requalification

Foundation: accepted Wrapper `26083db`, which includes the corrected endpoint and dependent source pins. The existing focused public store/load test and its 21-cycle diagnostic trace were rerun unchanged; this ticket adds only this checkpoint. The earlier failed attempt and REARM trace remain in their separate checkpoints.

## Pinned selected route and budget

The test checked the exact current config, original Vex source and checkout HEAD, saved 27-port observation, public `main.py`, renderer, corrected endpoint, prior bench, and `/usr/bin/verilator` SHA-256 pins before and after execution. The corrected endpoint was `c47db3fb7c8fbd87c5371a1cc60b868fd81b9a5de59f208a0445b9ab2ff3a540`; the renderer was `eb0693f2ef32a63efd0fe8fd705d5e87fa31370b1d53971a76af5b924f30cb30`. `build_wrapper(VexRiscvDualSimulationSelection(...), require_selected_p2b_binding=True)` emitted `VexRiscv.sv` SHA-256 `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`, exactly the accepted fixed candidate. The generated bench SHA-256 was `57db5489aeca16e2262491fe14e8fe332ef5c9caa14f5168a5426797247cecb0` and retained the source-reviewed uncached store/load program, independent delayed instruction/data sinks, reset/quiescence assertions, and fail-closed `%Fatal` check.

Preflight found `MemAvailable=14,358,116 KiB` and `/tmp` free `6,270,267,392` bytes, above the 12 GiB and 4 GiB launch gates. One focused command ran:

```text
python -m pytest -q tests/test_p2a_vexriscv_public_data_roundtrip.py::test_pinned_public_vexriscv_store_load --basetemp=/tmp/wrapper-p2a-vex-data-requal-run-26083db/pytest
```

It invoked exactly one `/usr/bin/verilator --binary --timing -j 1 -Wno-fatal --top-module tb --Mdir /tmp/wrapper-p2a-vex-data-requal-run-26083db/pytest/test_pinned_public_vexriscv_st0/obj` compile, with the generated bench, public `VexRiscv.sv`, pinned Vex source and corrected endpoint in that order, followed by one bounded `Vtb` run. Focused pytest passed `1/1` in 6.85 seconds. GNU Time measured 7.12 seconds wall and 399,124 KiB peak process RSS; the run root occupied 1,583,004 bytes. Exact argv and compiler/simulator outputs remain in `/tmp/wrapper-p2a-vex-data-requal-run-26083db/pytest/test_pinned_public_vexriscv_st0/`. Raw simulator stdout SHA-256 was `2d41c3469276479a0759343da517103684671948ca39fbd9a5677be50ce2e282`.

## Result

The public selected wrapper passed the pinned first instruction cache-line checks and the source-reviewed uncached data program. The independent data sink accepted a full-word store of `42` at byte address `0xf0001000` (CPU word address `0x3c000400`), held the request for three sink samples and returned one ACK. After the store response, the corrected endpoint launched the distinct read command with CYC/STB still high: the trace records data request two at cycle 189, its sink ACK at 191, CPU read response at 192, load retirement and `x3=42` writeback at 193, then the following NOP retirement at PC `0x80000010` at 194. The retained oracle reported `VEX_PUBLIC_DATA_PASS i_req=8 i_ack=8 d_req=2 d_ack=2 cpu_d=2 wb=1 exec=1 stored=0000002a`, followed by normal `$finish` and no `%Fatal`.

This verifies one exact public selected simulation fixture with an instruction line and a store/load roundtrip through independent sinks. It does not qualify other addresses, burst/error cases, other programs, physical RAM, production selection or P2-A closure.
