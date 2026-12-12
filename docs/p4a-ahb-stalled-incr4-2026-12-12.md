# P4-A SV source-labeled INCR4 stalled first beat — 2026-12-12

## Source, fixture, and commands

This is a frozen Wrapper P4-A/Phase 4 observation on accepted HEAD
`fc83320cb1c16d185a76711033df7dd6706dcacb`, following the read-only
[burst/HREADY source audit](p4a-ahb-burst-hready-boundary-2026-12-12.md).
`internal/ahblite_to_wishbone.sv` has SHA-256
`3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d`.
The test checks that byte hash **before compilation**. The tool pins for this
run are Verilator `5.054 2026-11-01 rev v5.054` and Python `3.13.2`.

Run `python3 -m pytest -q -s tests/test_p4a_ahb_stalled_incr4.py` for the
one Verilator `--binary --timing --top-module tb --Wno-fatal` compile and two
short simulations of the same binary (`+MODE=0` SINGLE, `+MODE=1` burst).
The bench is embedded in
[`tests/test_p4a_ahb_stalled_incr4.py`](../tests/test_p4a_ahb_stalled_incr4.py).
The run returned `1 passed in 5.72s`. The separate checks are
`python3 -m py_compile tests/test_p4a_ahb_stalled_incr4.py` and
`git diff --check`.
The worker refined assertions and reporting after that run without another
Verilator build; the final assertions were reviewed against the captured
edge outcomes below. The simulator result therefore applies to the same
bench and adapter, with the final added checks reviewed statically.

The CPU-independent fixture sets `HOLD_SINGLE_REQUEST=1` and
`REQUIRE_VALID_HTRANS=1`, using 32-bit address/data. Its independent WB slave
samples only rising-edge `cyc/stb/adr/we/wstrb`. It asserts ACK only after
three consecutive active samples with stable address, write enable, and
strobe. Withdrawal or change resets its count. A finite bench watchdog and
subprocess timeouts bound both simulations. `PRE` is immediately before the
rising edge; `POST` is after nonblocking updates. `ready` below is the
external `HREADYOUT`, and `count`/`grants` belong to the slave. No ACK is
scripted or fabricated.

## Observed edges

| Mode and edge | Pre-edge master and WB event | Post-edge WB `cyc/stb adr we sel` | Post-edge slave `count/ACK/grants` | Post-edge `HREADYOUT` |
| --- | --- | --- | --- | --- |
| Both 0 reset | `HRESETn=0` | `0/0 0x0000 0 0` | `0/0/0` | `0` |
| SINGLE 1 accept | `HREADY=1`, NONSEQ, `HBURST=000`, `HADDR=0x1040` | `1/1 0x1040 0 f` | `0/0/0` | `0` |
| SINGLE 2–3 wait | IDLE, `HREADY=0`; slave sees stable first and second requests | `1/1 0x1040 0 f` | `1/0/0`, then `2/0/0` | `0` |
| SINGLE 4 grant | Slave sees third stable request | `1/1 0x1040 0 f` | `3/1/1` | `0` |
| SINGLE 5 consume ACK | Pre-edge ACK=1 on still active request | `0/0 0x1040 0 f` | `3/0/1` | `1` |
| SINGLE 6 idle | No next transfer | `0/0 0x1040 0 f` | `0/0/1` | `1` |
| Burst 1 blocked | `HREADY=0`, NONSEQ, `HBURST=001`, `HADDR=0x1040` | `0/0 0x0000 0 0` | `0/0/0` | `1` (idle readiness) |
| Burst 2 accept | Same address/control, `HREADY=1` | `1/1 0x1040 0 f` | `0/0/0` | `0` |
| Burst 3 first ACK-free wait | `HREADY=0`, SEQ, `HADDR=0x1044`; pre-edge WB `1/1 0x1040 0 f`, ACK=0 | **`0/0 0x1040 0 f`** | `1/0/0` | `0` |
| Burst 4–6 bounded wait | SEQ and `HADDR=0x1044` held; slave sees request withdrawn | `0/0 0x1040 0 f` each edge | `0/0/0` each edge | `0` each edge |

The **first violated invariant is post-edge 3 request withdrawal**: a pending
first WB beat loses `cyc/stb` on an ACK-free edge. The slave sampled one
valid request at edge 3, then reset its count at edge 4 and never produced
ACK. `HREADYOUT` stayed low after burst acceptance, with no unsolicited
completion. The SINGLE positive control demonstrates that the same responder
can produce one qualified ACK and a later completion when the request holds.
The test passes by asserting this exact negative observation. If the source
behavior changes, its assertion reports `unknown/changed observation` with
the full pre/post trace; it does not silently promote the burst to supported.

`HBURST=000` SINGLE and `HBURST=001` INCR4 are **labels from this adapter's
source table**, not claims about an external AHB protocol encoding standard.
This trace qualifies only the first-beat stalled slice for the pinned SV
source and parameter setting. The withdrawn first beat prevents any inference
about later burst beats, their data phase or ordering, or full burst support.
It gives no ISA, real-core, VHDL, production-path, full AHB/P4-A, or CFG-02
closure. The adapter and upstream sources were not changed.
