# P4-A AXI4-Lite partial-write arbitration boundary

This source-only audit pins `internal/axi4lite_to_wishbone.sv` at SHA-256
`b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a`
and `internal/axi4lite_to_wishbone.vhd` at SHA-256
`5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b`.
It addresses only the default-off `DECOUPLED_WRITE_OPT_IN` path and the
frozen P4-A channel and ordering criterion. The source was reviewed at
Wrapper revision `40bab99`; no simulator was run for this audit.

| Selected input/state | SV source deduction | VHDL source deduction |
| --- | --- | --- |
| Idle, `AWVALID=1`, `WVALID=0`, `ARVALID=1` | `AWREADY=1`, `ARREADY=0` because any `AWVALID` suppresses it; AW is captured, and the state becomes `COLLECT_WRITE` (`internal/axi4lite_to_wishbone.sv:137-143,166-189`). | `AWREADY=1`, `ARREADY=0`; the edge saves AW and sets `aw_pending=1` (`internal/axi4lite_to_wishbone.vhd:229-233,257-283`). |
| AW has been captured; W remains absent; AWVALID later drops while ARVALID stays high | `ARREADY=0` because state is `COLLECT_WRITE`; no WB request launches until W is also captured (`internal/axi4lite_to_wishbone.sv:137-143,177-195`). | `ARREADY=0` because `aw_pending=1`; no WB request launches until both pending flags are set (`internal/axi4lite_to_wishbone.vhd:229-233,257-284`). |
| W eventually arrives and the write completes | The write is launched after both captures, then remains in the write ACK/response states until ACK and B consumption (`internal/axi4lite_to_wishbone.sv:177-202,212-215`). | The write launches on a later rising edge, then waits for ACK and B consumption (`internal/axi4lite_to_wishbone.vhd:257-267,286-301`). |

The selected serialized policy therefore blocks a held read while an
incomplete write is pending. The existing paired write-first and
read-first fixtures (`4ee22c4`/`119806a` and `c2c77d8`/`fa41850`)
exercise completed requests and responses. They do not measure an AW
captured without W for a prolonged interval, a timeout, or fairness under
repeated competing arrivals. This audit is a source deduction, not a
measured starvation or protocol-failure result. No fairness requirement
or timeout policy has been selected for this opt-in path.

A finite follow-up fixture, if selected, can hold AWVALID and ARVALID
together for one acceptance edge, deassert AWVALID, withhold WVALID for a
bounded number of cycles, and require no WB request or read handshake
before W arrives. It can then provide W, one delayed write ACK, BREADY,
and verify whether the held read is eventually accepted and completes.
An independent sink and per-channel counts would distinguish blocked
service from an unsolicited or duplicate transaction. That fixture is
not evidence in this document.

No production option, default behavior, support declaration, mandatory
gate, or P4-A status changes here. P4-A remains Open.
