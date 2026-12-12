# P4-A / P1-A bounded independent-channel write ordering — 2026-12-12

## Scope and source pin

Bounded independent-channel ordering check of the accepted default-off SV
AXI4-Lite option (`DECOUPLED_WRITE_OPT_IN`, added at `25a72af`) in the
isolated `wrapper-p4a-axi4lite-ordering` workspace. `internal/axi4lite_to_wishbone.sv`
was pinned before compile at SHA-256
`b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` and is
unchanged. The accepted AW-then-W test
(`tests/test_p4a_axi4lite_write_optin.py`), checklist/ledger, `main.py`,
Inspector and upstream sources were not touched. This note and
`tests/test_p4a_axi4lite_write_ordering.py` are the only new files and are
left uncommitted.

## Method

`tests/test_p4a_axi4lite_write_ordering.py` drives the DUT instantiated at
`DECOUPLED_WRITE_OPT_IN=1` with a synthetic AXI4-Lite master and an
independent WB sink. The master holds each channel past its handshake to
probe double acceptance; the sink ACKs only after the request is visible and
stable across two negedge samples, and counts requests/ACKs independently.
Per run the oracle asserts: each AXI handshake accepted exactly once, no WB
activity before both handshakes completed, exact captured
address/data/strobe on WB, fields stable until one delayed ACK, and one
BVALID/BRESP held with BREADY low then consumed exactly once. Any divergence
fatal-prints the first failing field with edge timing.

Counts: one compile attempt failed at parse (bench used reserved word
`edge`; renamed `edge_n`; no executable produced), then exactly one
successful Verilator `--binary --timing` compile and exactly two simulator
runs of the same executable: `+SCENARIO=1` (W before AW) and
`+SCENARIO=2` (AW and W same cycle).

## Observations

Both runs passed every oracle check (`ORDERING_PASS` asserted in each
stdout). Deterministic bench edge plan, printed by `WB_REQ_FIRST` /
`ORDERING_PASS` and consistent with the passing checks (reset edge 0, first
ready edge 1):

- Scenario 1 (W before AW): W handshake at edge 2 with payload
  `dead0001`/strobe `0011`; the W bus was then changed to `beef0002`/`1100`
  with WVALID still high. AW handshake and WB launch at edge 3 with
  address `0000cafe` and the captured W payload `dead0001`/`0011` — the
  captured payload won over the changed bus, proving independent W capture.
  Edge 4 probed double acceptance with both VALIDs held (READY low, no new
  handshakes) while the request stayed stable; sink sampled the request at
  edges 3 and 4, ACK asserted after the second stable sample and consumed at
  edge 5 with BVALID=1/BRESP=OKAY. B held with BREADY low at edge 6,
  consumed exactly once at edge 7. No WB activity at any sample before
  edge 3; no second request or ACK.
- Scenario 2 (AW/W same cycle): both handshakes and the WB launch at edge 2
  with address `0000beef`, data `12345678`, strobe `1110`; buses were then
  changed (`deadbeef`/`99999999`/`0001`) and the registered request stayed
  exact through edge 3 (double-acceptance probe). Sink sampled at edges 2
  and 3, ACK consumed at edge 4 with BVALID/BRESP OKAY, held at edge 5,
  consumed once at edge 6. No WB activity before edge 2.

No first failing field was observed; no defect in the opted-in ordering
behavior is demonstrated by this check, and no production correction was
made.

## Validation

- `python3 -m pytest -q tests/test_p4a_axi4lite_write_ordering.py`:
  1 passed (one compile, two runs).
- `python3 -m py_compile tests/test_p4a_axi4lite_write_ordering.py`: pass.
- `git diff --check`: pass. No commit created; both files left untracked.

## Untested limits

Explicit error response (`wb_err_i` -> SLVERR) was left open in these two
runs; concurrent/simultaneous read-write traffic, back-to-back transactions,
reset during a partial request or response, widths beyond 32 bits, varied WB
timing, and the VHDL adapter remain unexercised. This is a bounded ordering
observation, not a full AXI4-Lite or P4-A qualification, and adds no gate.
Supervisor review remains necessary before any wider use.