# P4-A opt-in AHB SINGLE with an independent stalled Wishbone slave — 2026-12-10

## Scope and source pin

This is a bounded, CPU-independent qualification of `HOLD_SINGLE_REQUEST=1` at repository revision `7a5b258130249c5a3e59b207c2119d47229aaa8d`. The test pins `internal/ahblite_to_wishbone.sv` SHA-256 to `610ddf680b005194dfaf9da12ee95e456ae2ed94695eeaffef2524164581bcb1`. Local tool: `/usr/bin/verilator`, `Verilator 5.054 2026-11-01 rev v5.054`.

The one effective compile argv, with `T` representing the unique absolute directory created by `tempfile.TemporaryDirectory(prefix="p4a_stalled_slave_")`, is:

```text
/usr/bin/verilator --binary --timing --top-module tb --Wno-fatal --Mdir T/obj T/tb.sv /home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-ahb-stalled-slave/internal/ahblite_to_wishbone.sv
```

The three executable argv are `T/obj/Vtb +MODE=0` (read), `T/obj/Vtb +MODE=1` (write), and `T/obj/Vtb +MODE=2` (no ACK). Compile and run timeouts are 120 and 10 seconds, respectively. `T` changes per invocation; the argv above shows every fixed argument.

## Independent responder and edge oracle

The test instantiates one adapter with `HOLD_SINGLE_REQUEST=1`. Each run resets at edge 0 and presents one aligned 32-bit NONSEQ SINGLE address at edge 1 (`0x1040` for read/no-ACK; `0x1084` for write). The master then presents IDLE and holds its accepted address, direction, size, and write data `0x63b4e219` through the wait. `HREADY` is high for acceptance and low during the stall. No second transfer is presented.

The Wishbone responder samples only `wb_cyc`, `wb_stb`, `wb_adr`, `wb_we`, and `wb_wstrb` at rising edges. It requires three **consecutive** active samples with stable address, direction, and select before asserting ACK. A withdrawn or changed request resets the count and suppresses ACK. Mode 2 disables ACK while retaining the same request qualification logic. The responder drives read value `0xa5c31d72` independently of the adapter. Trace rows are sampled one time unit after rising-edge updates.

The external-pin oracle checks the accepted address/control (`we=0` or `1`, `sel=f`), active request at every wait edge, stable write data, zero `HRESP`, and `HREADYOUT=0` before the response. It checks exactly one slave grant, exactly one `HREADYOUT` rising transition, request release on completion, and `HRDATA=0xa5c31d72` at and after completion. It does not use the adapter's internal `ready` register.

| Run | Edges 1–4 | Edge 5 | Edge 6 / bound |
| --- | --- | --- | --- |
| Read | `cyc/stb=1/1`, `adr=0x1040`, `we=0`, `sel=f`; responder counts 0,1,2,3 and asserts its sole ACK at edge 4; `HREADYOUT=0` | `cyc/stb=0/0`, ACK clears, `HREADYOUT=1`, `HRDATA=0xa5c31d72` | Ready and read value remain stable; no second grant |
| Write | Same qualification, `adr=0x1084`, `we=1`, `sel=f`, `datw=0x63b4e219` | One completion and request release; `HRDATA=0xa5c31d72` | Ready and read value remain stable; no second grant |
| No ACK | `cyc/stb=1/1`, `adr=0x1040`, `we=0`, `sel=f`; no grant or completion | Still stalled | Request remains asserted, no ACK or completion through edge 9 |

Observed classification: `one_qualified_ack_one_completion` for read and write, and `bounded_stall_no_completion` for the no-ACK variant. The focused pytest passes because those exact classifications match the independent oracle. This evidence covers only these bounded SINGLE transfers; it makes no full AHB, burst, ISA, production selection, P4-A closure, or CFG-02 closure claim.

## Verification

`python -m pytest -q -s tests/test_p4a_ahb_stalled_slave.py`: one test passed, with one Verilator compile and three short runs of 7, 7, and 10 edges. `python -m py_compile tests/test_p4a_ahb_stalled_slave.py` and `git diff --check` passed. The two new files are left uncommitted for serial supervisor review.
