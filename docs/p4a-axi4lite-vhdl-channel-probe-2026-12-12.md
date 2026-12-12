# P4-A VHDL AXI4-Lite channel/response probe — 2026-12-12

## Frozen setup and execution

This CPU-independent negative probe uses the VHDL adapter at
`internal/axi4lite_to_wishbone.vhd`. The test checks its complete byte SHA-256
before invoking GHDL:
`e36b6503625a7577444e898e80a6c079367db12636180d368955194af62e27a0`.
The accepted source audit `8847a79` predicted the behavior, but the observations
below come from simulator pins. GHDL `6.0.0` ran with VHDL-2008 (`--std=08`).

The worker's initial bounded execution used **one successful analysis**, **one successful
elaboration**, and **two short runs** of the same synthetic testbench, with
`SCENARIO=1` and `SCENARIO=2`. Each run reached `finish` at 60 ns; the bench has
a 100 ns failure watchdog, the command has a 90 ns stop time, and Python gives
each run a 10-second timeout. The bench and GHDL work library lived in one
temporary directory. The test's parser requires every PRE and POST sample for
edges 0 through 5, exactly one stable-request sink ACK in each run, and the
specified frozen pin values. A changed trace fails rather than being reclassified
as compliant.

The independent Wishbone sink observes only WB pins. It stores the visible
address, write-enable, data, and select on the first falling edge after launch,
checks them again on the next falling edge, and then raises ACK for the following
rising edge. It rejects a changed or withdrawn request and an ACK without that
stable request. For the read it supplies `89ABCDEF` at ACK. AXI response READY
stays low in both scenarios.

## Measured edge samples

`PRE` is 5 ns before the numbered rising edge; `POST` is 1 ns after it, after
signal updates. Thus the early write is first visible at `POST 2`. The samples
below are directly from GHDL output; the source audit explains the mechanism.

| Scenario | Sample | Relevant observed pins |
| --- | --- | --- |
| Write | `POST 1` | `AWREADY=1`, `WREADY=0` |
| Write | `PRE 2` | `AWVALID/AWREADY=1/1`, `WVALID/WREADY=0/0`, `ACK=0` |
| Write | **`POST 2`** | **`WB CYC/STB/WE=1/1/1`, address `00001040`, data `DEADBEEF`, select `1`**; `WREADY=1`, `BVALID=0` |
| Write | `PRE 3` | Accepted W: `WVALID/WREADY=1/1`, input data `12345678`, strobe `E`, `ACK=0` |
| Write | `POST 3` | WB data/select remain **`DEADBEEF/1`**; `WREADY=0` |
| Write | `PRE 4` | `ACK=1`, `BREADY=0`, `WB CYC=1` |
| Write | `POST 4` | Sink accepted one write at edge 4 with `00001040/DEADBEEF/1`; `WB CYC/STB=0/0`, `BVALID=1`, `BRESP=OKAY` |
| Write | `PRE 5` → `POST 5` | `BREADY=0` throughout; `BVALID` changes **`1 → 0`**, `BRESP` remains OKAY |
| Read | `PRE 2` | `ARVALID/ARREADY=1/1`, `ACK=0` |
| Read | `POST 2` | `WB CYC/STB/WE=1/1/0`, address `00002080`, `RVALID=0` |
| Read | `POST 3` | WB request remains visible; `ACK=0` |
| Read | `PRE 4` | Sink ACK has risen, `RREADY=0`, `WB CYC=1` |
| Read | `POST 4` | Sink accepted one read at edge 4; `WB CYC/STB=0/0`, `RVALID=1`, `RDATA=89ABCDEF`, `RRESP=OKAY` |
| Read | `PRE 5` → `POST 5` | `RREADY=0` throughout; `RVALID` changes **`1 → 0`**, while `RDATA=89ABCDEF` and `RRESP=OKAY` remain |

The earliest observed mismatch with the channel contract is the write request
at `POST 2`: WB starts with `DEADBEEF/1` although WVALID is low and no W
handshake has occurred. The later accepted `12345678/E` payload does not change
the visible WB request. BVALID and RVALID each last one POST sample after the
sink ACK and disappear at the next rising edge despite their READY pins being
low. These are negative observations of this pinned legacy adapter, **not an
AXI4-Lite compliance claim**.

## Checks and limits

The worker's focused invocation was
`python -m pytest -q -s tests/test_p4a_axi4lite_vhdl_channel_probe.py`.
It collected one test and both GHDL runs completed, but pytest reported
`1 failed` because the initial read oracle incorrectly expected `ACK=1` at
`POST 3`; measured `ACK=0` was the first assertion mismatch. The assertion was
corrected to `ACK=0` from the complete trace. The worker made no further GHDL
call under its two-run budget. During serial review, the supervisor ran only
`python -m pytest -q tests/test_p4a_axi4lite_vhdl_channel_probe.py` against
the corrected oracle: **1 passed** with one additional analysis, elaboration
and two short runs. The aggregate is two analyses, two elaborations and four
short runs, including the first failed assertion. Worker `py_compile` and
whitespace checks passed, and the supervisor rerun confirms the final focused
test passes without changing RTL or the measured negative classification.

This probe covers one 32-bit AW-before-W ordering, one AR ordering, one stable
delayed WB ACK timing, OKAY responses, and the immediate next response edge.
It does not measure other orderings, error responses, reset transitions, other
widths, a VHDL correction, or production adapter selection. It makes no P4-A
or M1 closure claim and adds no gate.
