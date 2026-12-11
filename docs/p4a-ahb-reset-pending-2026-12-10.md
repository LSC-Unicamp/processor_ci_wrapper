# P4-A pending-read reset edge check — 2026-12-10

This is one CPU-independent reset case for the opt-in SV `ahb_to_wishbone` adapter with `HOLD_SINGLE_REQUEST=1` and `REQUIRE_VALID_HTRANS=1`. The tested source SHA-256 is `3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d`; the test asserts this pin. It does not select these options in production.

One Verilator 5.054 build used `/usr/bin/verilator --binary --timing --top-module tb --Wno-fatal --Mdir T/obj T/tb.sv <this-worktree>/internal/ahblite_to_wishbone.sv`, where `T` is the private `p4a_ahb_reset_*` temporary directory. One `T/obj/Vtb` run completed under a ten-second timeout. The focused test ran three times while its trace and internal completion-pulse assertion were finalized; the last run passed. No broader suite was run.

| Observation | Clock edge or phase | Result |
| --- | --- | --- |
| Accepted NONSEQ read at `0x1040`, no ACK | 1–2 | `wb_cyc/stb=1/1`, address stable, `HREADYOUT=0` |
| Assert asynchronous low reset while a late ACK and `0xdeadbeef` are present | before edge 3 | Request immediately clears; `HREADYOUT=0`; internal completion pulse stays low |
| Keep reset low with late ACK, then release it while `HTRANS=IDLE` and `HWRITE=1` | 3–5 | No Wishbone request or completion pulse; `HRDATA` remains unchanged. `HREADYOUT` rises at edge 4 because the adapter is idle after reset, so that level alone is not counted as a completed transfer. |
| Present a new NONSEQ read at `0x1044`, then ACK with `0xa5c31d72` | 6–7 | New request uses `0x1044`; one completion pulse appears at edge 7 and `HRDATA` becomes `0xa5c31d72` |

The observed completion-pulse vector at edges 0–7 is `0,0,0,0,0,0,0,1`. External request, address, ready, read-data and response pins are asserted independently; the adapter's internal `ready` pulse is additional evidence to distinguish idle `HREADYOUT=1` from completion. This establishes cancellation and recovery for one pending read with one late ACK. It does not cover pending writes, all reset phases, AHB burst timing, full protocol support, CPU ISA, production selection, P4-A closure, or CFG-02 equality.

Validation: `python3 -m pytest -q -s tests/test_p4a_ahb_reset_pending.py` passed one test against real Verilator; `python3 -m py_compile tests/test_p4a_ahb_reset_pending.py` and `git diff --check` passed.
