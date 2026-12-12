# Generated SV AXI4-Lite legacy behavior: bounded retry, 2026-12-12

This is the single retry from accepted Wrapper foundation `52f57531ab8bd4ecc99ae982953eb511cb354aa9`. The first compile and run, followed by an unrun test narrowing, are retained in `p4a-axi4lite-generated-sv-legacy-behavior-2026-12-12.md`. This retry used that final narrowed test source unchanged. No production, ledger, or checklist file changed.

Before running HDL, all five SHA-256 source pins in `tests/test_p4a_axi4lite_generated_sv_legacy_behavior.py` matched: `main.py`, `core/make_wrapper.py`, `core/bus_defines.py`, `templates/wrapper_sv.j2`, and `internal/axi4lite_to_wishbone.sv`. `MemAvailable` was 27,090,534,400 bytes (threshold 12 GiB); `/tmp` free was 16,156,692,480 bytes (threshold 4 GiB). Verilator was `/usr/bin/verilator`, version 5.054.

Command: `python -m pytest -q -s tests/test_p4a_axi4lite_generated_sv_legacy_behavior.py`. The test generated the wrapper in one isolated `/tmp/p4a-generated-legacy-*` root. It made exactly one fresh focused Verilator compile using `--binary --timing --Wno-fatal -j 1 -DSIMULATION --top-module tb`, with a 90-second compile cap, followed by one short simulation within the remaining 90-second budget. The compile succeeded; peak process RSS was **398,568 KiB**, and scratch files totaled **844,888 bytes** after compilation, before the short run and temporary-root cleanup. Pytest reported `1 passed in 5.34s`.

The short run exited successfully at its first BVALID:

```text
EVENT AW_ACCEPT cycle=2 addr=00001040
EVENT WB_LAUNCH cycle=3 addr=00001040 data=a1b2c3d4 sel=d
EVENT W_ACCEPT cycle=8 data=a1b2c3d4 strb=d
EVENT WB_ACK cycle=10
EVENT BVALID cycle=11
GENERATED_LEGACY_BOUNDARY_PASS aw=2 launch=3 w=8 ack=10 b=11 samples=8
```

The generated 32-bit, core-only wrapper selects the adapter's default legacy branch. In this fixture, it accepted AW before W, launched a Wishbone write while WVALID was low and before W acceptance, then accepted W, received the delayed Wishbone ACK, and presented BVALID. This is the exact bounded behavior observed; it does not establish broad AXI4-Lite support.

The first run's duplicate AW assertion occurred at 117 ns, corresponding to the following rising edge (cycle 12). The narrowed retry finished at 107 ns (cycle 11) on the first BVALID, so it did not observe that later edge. The prior duplicate AW diagnostic remains valid evidence of the original run but is not further classified by this retry. No HDL was rerun after this attempt.
