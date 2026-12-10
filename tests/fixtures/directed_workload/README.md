# WRAP-01-T4 synthetic classic directed fixture

Origin: authored synthetic bus-master stub in this repository; no external core revision or ISA claim. The fixture runs through the real Verilator `verification_top`/`Memory`/`soc_main.cpp` harness with `simulation_cycles=40`, the default `internal/memory.hex`, and the named `synthetic_classic_store_load_tohost_v1` plan.

Expected accepted transfers, in order: cycle 12 word write `0xA1B2C3D4` to byte address `0x20`; cycle 14 read of that word with the same response data; cycle 16 legacy signature write `0x5` to `0x3C`; cycle 18 reserved tohost completion write `0xC0DEF00D` to `0xFC`. The independent plan also requires `sel=0xF`, `core` port identity, and exactly one final tohost write. The response monitor checks ACK edges and response cardinality. `END_OF_SIM` is not testcase completion.

With Verilator flag `-DINJECT_EXTRA`, the same stub inserts an accepted write of `0x9` to `0x24` after the signature and moves tohost to cycle 20. The signature still passes, while the directed gate must return `failed` at the first plan divergence. Both variants use the same memory responder and named profile. A passing result establishes this synthetic directed workload only; it does not qualify a real processor, VHDL, or the shared integration report.

The M1 test selects `-DTEST_MASKED_STORE` and
`-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2` through the SV validator. The full
write at cycle 16 seeds `0xA1B2C3D4`. A write of `0x11223344` with mask
`0xA` at cycle 22 replaces byte lanes 3 and 1. The read at cycle 28
returns `0x11B233D4`, followed by the signature at cycle 34 and tohost at
cycle 40. Each request has two wait edges before ACK, and consecutive
requests keep `cyc` and `stb` asserted. The test checks the response monitor
and exact accepted-event plan independently of the signature-smoke result.
