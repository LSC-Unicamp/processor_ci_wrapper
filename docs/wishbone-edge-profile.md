# WRAP-01-T3 Wishbone edge profile

Status: approved for the frozen WRAP-01-T3 synthetic fixtures by the main coordinator's 2026-11-27 `coordination/wrapper-wishbone-timing-decision.md`. This profile is not a claim that every pinned core uses the timing variant, nor a production qualification result.

The monitor observes each exposed bus port independently at rising clock edges. `core` and `data_mem` identify interfaces; their count says nothing about whether the ports reach separate physical memories. Address is the 32-bit byte address at the Wrapper harness boundary, `sel` selects byte lanes, and write data is meaningful only when `we=1`. Read data is checked at an ACK edge. An explicit profile must be selected for any later protocol result; unknown buses cannot silently inherit this one.

For this initial classic, non-pipelined profile, `cyc && stb` presents a request. `ack` on that same edge completes one transfer. `ack` without both `cyc` and `stb` is unsolicited. When a presented request has no ACK, the master must keep `cyc`, `stb`, `we`, `addr`, `sel`, and write data stable through the accepting edge. Dropping the request or changing one of those fields before ACK is a violation. Reset cancels pending requests and starts a new epoch; a post-reset ACK without a newly presented request is unsolicited. Consecutive edges with `cyc && stb && ack` represent consecutive transfers, even when fields are equal: repeated payload alone cannot identify a duplicate. Exact cardinality against an independent expected plan is required to detect extra transfers.

`WB_EDGE` is an evidence record, emitted only when the `TRACE_WB_EDGES` environment flag is set, with fields `port,rst_n,cyc,stb,ack,we,addr,sel,wdata,rdata,cycle`. All values are captured from the stable pre-edge bus state at a rising edge; address and data are hexadecimal, control fields are decimal 0/1. The harness records both `core` and `data_mem` in split mode, including idle and reset edges. Existing `BUS`, `ACCEPTED_EVENT`, signature and `END_OF_SIM` formats stay byte-compatible.

The accepted pure monitor consumes ordered `WB_EDGE` records by port and reset epoch and reports the first protocol violation with port and cycle. An independent expected-event plan remains a separate comparison. Malformed/absent evidence is distinct from a failing protocol check. `END_OF_SIM` remains a fixed-loop marker, not testcase completion. Production validation remains smoke-only until the response monitor, explicit workload completion, and report promotion contract are reviewed together. VHDL needs equivalent edge evidence before parity can be claimed.

## Strict SV memory address checking

The synthetic SV Memory profile selects the module parameter
`STRICT_ADDRESS_CHECKS=1`. A request uses a four-byte-aligned byte address
and a transfer spans `DATA_WIDTH / 8` bytes. The whole span must fit within
`MEMORY_SIZE`, including byte lanes disabled by the select mask. The
responder checks the full address and the exclusive end in 33 bits before
address truncation. It suppresses ACK and writes for an invalid request.
When sampled at a rising edge, a misaligned or out-of-range request ends
the simulation with an explicit fatal diagnostic and a nonzero exit.

The parameter defaults to zero for the existing SV harness. Seeded per-port
wait scheduling and VHDL evidence are separate M1 work.
