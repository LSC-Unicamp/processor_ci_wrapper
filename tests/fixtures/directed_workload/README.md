# WRAP-01-T4 synthetic classic directed fixture

Origin: authored synthetic bus-master stub in this repository; no external core revision or ISA claim. The fixture runs through the real Verilator `verification_top`/`Memory`/`soc_main.cpp` harness with `simulation_cycles=40`, the default `internal/memory.hex`, and the named `synthetic_classic_store_load_tohost_v1` plan.

Expected accepted transfers, in order: cycle 12 word write `0xA1B2C3D4` to byte address `0x20`; cycle 14 read of that word with the same response data; cycle 16 legacy signature write `0x5` to `0x3C`; cycle 18 reserved tohost completion write `0xC0DEF00D` to `0xFC`. The independent plan also requires `sel=0xF`, `core` port identity, and exactly one final tohost write. The response monitor checks ACK edges and response cardinality. `END_OF_SIM` is not testcase completion.

With Verilator flag `-DINJECT_EXTRA`, the same stub inserts an accepted write of `0x9` to `0x24` after the signature and moves tohost to cycle 20. The signature still passes, while the directed gate must return `failed` at the first plan divergence. Both variants use the same memory responder and named profile. A passing result establishes this synthetic directed workload only; it does not qualify a real processor, VHDL, or the shared integration report.

The M1 test selects `-DTEST_MASKED_STORE` and
`-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2` through the SV validator under the
named `synthetic_masked_store_load_tohost_ack2_v1` profile. The full
write at cycle 16 seeds `0xA1B2C3D4`. A write of `0x11223344` with mask
`0xA` at cycle 22 replaces byte lanes 3 and 1. The read at cycle 28
returns `0x11B233D4`, followed by the signature at cycle 34 and tohost at
cycle 40. Each request has two wait edges before ACK, and consecutive
requests keep `cyc` and `stb` asserted. The named profile's response
monitor, exact accepted-event plan, exact response comparison, and
exactly-one-final-tohost gate promote the result to a directed pass and
clear `smoke_only`. Adding `-DINJECT_EXTRA` keeps the signature and monitor
passing, but the extra accepted write fails the exact plan at index 4 and
the result stays smoke-only `directed_failed`. Only this explicitly named
synthetic directed profile clears `smoke_only` when the full gate passes;
plain signature success, other workload IDs, real cores, VHDL, ALU/branch/
jump behavior, separate physical memories, and the shared integration
report remain unqualified.

Under `-DSTRICT_ASSERT_SENTINEL` the fixture adds exactly one test-gated
immediate assertion (WRAP-01/M1 strict-mode evidence): on every positive
edge while the FSM is in STORE after reset it requires an impossible
`core_addr` and fails with `$fatal(1, "STRICT_ASSERT_SENTINEL")`. A strict
validator run (`simulation_mode='strict'` plus the five reviewable warning
waivers for the harness/fixture classes) aborts at runtime carrying the
sentinel text, with no directed promotion. The default compatibility
command keeps `--no-assert`, under which Verilator never evaluates this
assertion, so the named directed plan still passes. Without the define the
fixture elaborates exactly as before.
