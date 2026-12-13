# Public typed PicoRV32 two-fetch runtime checkpoint

Risk: high, because a generated binding can lint while miswiring a real core. Budget: one resource-gated Verilator `-j 1` compile and one short run, with no additional broad suite. The run used the public `typed_sv_direct` route, the pinned PicoRV32 source, all 25 explicit parameters and all 14 explicit endpoint actions. The testbench was an independent Wishbone sink; it held each read request for two stable samples before one ACK and returned `0x00000013` (`addi x0,x0,0`). Reset covered three rising clock edges.

The focused command `RUN_P2B_PICO_TYPED=1 python -m pytest -q -s tests/test_p2b_public_typed_sv_direct.py::test_public_typed_pico_two_delayed_fetches` passed on its first HDL attempt in 5.58 seconds. The sink accepted fetch addresses 0 and 4 in order, observed two held samples for each, issued exactly two ACKs, and saw no repeated 0 or 4 during the eight-cycle post-response window. The test checks stable address, write direction, select and write-data fields while each request is held. There was no observed data load/store or broader program completion.

Pinned SHA-256 values: source `0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`; config `2f39cae105d644105bb9940363bf0a7fd65526c74e88fbbd03cf63ecbae20518`; canonical plan `052f65d4e402fd49268a612dc5c2227a8c02f0202b73c6b70e60d63b66da16a5`; generated wrapper `ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7`; testbench `6f49d327f49ea3cee96e7f6e764f9ab4e52a04c5a47f8275021655a55c9c85f0`. All source, config, plan and wrapper pins were rechecked after execution. The tool was Verilator 5.054.

The exact compile argv was:

```text
/usr/bin/time -v -o /tmp/pytest-of-gabcro/pytest-570/test_public_typed_pico_two_del0/compile.time /usr/bin/verilator --binary --timing -j 1 --top-module tb -Wno-fatal -DSIMULATION --Mdir /tmp/pytest-of-gabcro/pytest-570/test_public_typed_pico_two_del0/obj /tmp/pytest-of-gabcro/pytest-570/test_public_typed_pico_two_del0/tb.sv /tmp/pytest-of-gabcro/pytest-570/test_public_typed_pico_two_del0/source/picorv32.v /tmp/pytest-of-gabcro/pytest-570/test_public_typed_pico_two_del0/output/pico.sv
```

The exact run argv was:

```text
/usr/bin/time -v -o /tmp/pytest-of-gabcro/pytest-570/test_public_typed_pico_two_del0/run.time /tmp/pytest-of-gabcro/pytest-570/test_public_typed_pico_two_del0/obj/Vtb
```

The compile and run exited zero. GNU Time measured 5.24 seconds and 399,180 KiB peak process RSS for compile, and less than 0.01 seconds and 3,876 KiB for the run. Retained scratch files totalled 1,172,152 bytes. Preflight required at least 12 GiB `MemAvailable` and 4 GiB free `/tmp`. Python syntax and diff checks passed.

This qualifies one source-pinned generated Wishbone Single read path and its selected tie-offs only to the observed extent. It does not prove the electrical safety of unused/constant ports across other Pico features, write/data response behavior, reset cancellation, parameter variants, VHDL parity or general adapter transformation. P2-B remains Open under the frozen criteria; the checklist and 13 gate IDs are unchanged.
