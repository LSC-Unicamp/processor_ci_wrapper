# SV core feedback requalification after VHDL opt-in source change

Foundation `799d55d428bdc6b832bb4443e4aebbd9aa5c7b48`. The public VHDL
AXI-Lite core-only opt-in addition changed `main.py` and
`core/make_wrapper.py`; the existing SV executable fixture's other three
source pins still matched. Its two stale pins were updated to SHA-256
`2af8e4e6430487a697cd24b79aa2559c418a4565218326f83c7325c3fd3263e4`
and `60b73c7aef0254479c8f63a497cbdf5aaebd2427982d56c33c4a7feaaaf1dcc0`
respectively. No testbench or production source changed in this slice.

One focused resource-gated invocation passed:

```bash
python -m pytest -q -s tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py::test_public_generated_sv_core_optin_runtime
```

At launch, MemAvailable was 24,394,336 KiB and `/tmp`
free space was 16,103,870,464 bytes. The one Verilator 5.054 compile used
`--binary --timing --Wno-fatal -j 1 -DSIMULATION --top-module tb`, the
independent `/tmp/p4a-public-sv-optin-70up1wpo` build root, and `/usr/bin/time
-f %M` for peak process RSS. It reached 399,124 KiB RSS and 865,129 bytes of
scratch files. Pytest completed in 5.21 seconds. The raw log SHA-256 is
`64886dd25c87bd02e30ea4ece293ebb0918e48489ab09da4fde52236cd522874`.

The selected generated instance still bound eight AXI-Lite feedback inputs
and set `DECOUPLED_WRITE_OPT_IN=1`. The independent sink saw one AW at cycle
2, one W at 8, one WB request at 9, one delayed ACK at 13, one B response at
14, and response consumption at 22 after eight held cycles, with no bounded
duplicate. Forty-four directly implicated pure feedback and public-route
checks passed. This requalifies only the selected 32-bit SV core fixture on
the new source bytes; P2-B/P4-A and broader protocol/topology behavior remain
Open.
