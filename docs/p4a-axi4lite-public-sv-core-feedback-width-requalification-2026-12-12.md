# Public SV AXI-Lite feedback requalification after width guard

Foundation: Wrapper `feb5ecdce2b813e03ef90415d9f5cac4a87358e4`, with the
selected true-only feedback width guard integrated. Only the two stale pins in
`tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py` changed:
`main.py` is now SHA-256
`ae951d7ae575cd7105962b00149f6b6f46c1e8fefda372e9b551a17c692aead0`
and `core/make_wrapper.py` is now
`075ef7a4041bdbd9184d67d78b7be4460ec26c7b6d88df3ad27d6cd67766d883`.
The other three source pins matched without edits. The generated adapter
remained the 32-bit, single-core SV AXI-Lite true selection.

One focused invocation passed:

```bash
python -m pytest -q -s tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py::test_public_generated_sv_core_optin_runtime
```

It used one Verilator `--binary --timing --Wno-fatal -j 1 -DSIMULATION
--top-module tb` compile and one short run. The source pin and
resource preflight passed at 24,442,696 KiB MemAvailable and 16,117,800,960
bytes free in `/tmp`. The compile command used `/usr/bin/time -f %M`, separate
`/tmp/p4a-public-sv-optin-bx7mzkv8` build root, and the pinned testbench,
generated wrapper, core, and adapter. Peak compile process RSS was 399,004
KiB; scratch files totaled 865,126 bytes. Pytest completed in 5.36 seconds.
Fifteen directly implicated pure feedback controls also passed.
The raw pytest log SHA-256 is
`1dcd0ebc5b04c79f81b4d716e974b566fc4b9c5eeed9017323188b9f500a2e07`.

The independent delayed Wishbone sink observed one AW acceptance at cycle 2,
one W at 8, one WB request at 9, one ACK at 13, one B response at 14, and
consumption at 22 after eight held B cycles. The generated Processor instance
bound all eight checked adapter outputs to their matching inputs, and the
adapter instance selected `DECOUPLED_WRITE_OPT_IN=1`. There was no bounded
duplicate request or response. This requalifies that one fixture on the new
source bytes; P2-B and P4-A remain Open for broader mapping, topology,
protocol and production support.
