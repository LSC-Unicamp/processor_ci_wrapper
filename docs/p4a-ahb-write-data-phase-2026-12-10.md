# P4-A bounded AHB write-data phase observation — 2026-12-10

## Scope, source, and command

This is one CPU-independent timing slice of the opt-in adapter at repository revision `c431f4030ac3cc6943caa22facd1d497dafaa6b9`. The unchanged source is `internal/ahblite_to_wishbone.sv`, SHA-256 `610ddf680b005194dfaf9da12ee95e456ae2ed94695eeaffef2524164581bcb1`; the test checks this hash. The instance sets `HOLD_SINGLE_REQUEST=1`. Local tool: `/usr/bin/verilator`, `Verilator 5.054 2026-11-01 rev v5.054`.

One test invocation generated one independent SystemVerilog AHB master and Wishbone sink, compiled once, and ran the executable twice. Its effective argv is below. `T` means the unique absolute directory returned by `tempfile.TemporaryDirectory(prefix="p4a_ahb_data_phase_")`; replacing `T` with that directory is the only run-dependent substitution.

```text
/usr/bin/verilator --binary --timing --top-module tb --Wno-fatal --Mdir T/obj T/tb.sv /home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-ahb-write-data-phase/internal/ahblite_to_wishbone.sv
T/obj/Vtb +MODE=0
T/obj/Vtb +MODE=1
```

The compile timeout was 120 seconds and each executable timeout was 10 seconds. Each run used four rising edges, edge 0 through edge 3. `PRE` reports pins immediately before the named edge, which are the values sampled at that edge. `POST` reports the pins after nonblocking assignments settled. `SINK` reports the independent Wishbone sink's sample at its ACK edge. Its ACK is asserted only while `wb_cyc && wb_stb` and grant is enabled after edge 1.

## Valid NONSEQ SINGLE write: address and data phases

At edge 1 the master presents aligned word address `0x1084`, `HTRANS=NONSEQ`, `HWRITE=1`, `HSIZE=word`, `HBURST=SINGLE`, and `HREADY=1`. `HWDATA=0x11223344` is a distinct sentinel at this address edge; it is not this transfer's write payload. Only after edge 1 does the master change `HWDATA` to `0xd3a5c719` for the write-data phase. It presents IDLE and holds `HREADY=0` while the response is pending. The sink accepts the Wishbone request and ACK at edge 2. After `HREADYOUT` rises, the master presents `HREADY=1` at edge 3. This establishes an address acceptance edge followed by a separate write-data edge in this fixture.

```text
PRE edge=0 trans=0 write=0 hready=0 hout=0 hwdata=00000000 cyc=0 stb=0 ack=0 datw=00000000 count=0
POST edge=0 trans=0 write=0 hready=0 hout=0 hwdata=00000000 cyc=0 stb=0 ack=0 datw=00000000 count=0
PRE edge=1 trans=2 write=1 hready=1 hout=1 hwdata=11223344 cyc=0 stb=0 ack=0 datw=11223344 count=0
POST edge=1 trans=2 write=1 hready=1 hout=0 hwdata=11223344 cyc=1 stb=1 ack=0 datw=11223344 count=0
PRE edge=2 trans=0 write=1 hready=0 hout=0 hwdata=d3a5c719 cyc=1 stb=1 ack=1 datw=d3a5c719 count=0
SINK edge=2 adr=00001084 we=1 sel=f data=d3a5c719 ack=1
POST edge=2 trans=0 write=1 hready=0 hout=1 hwdata=d3a5c719 cyc=0 stb=0 ack=0 datw=d3a5c719 count=1
PRE edge=3 trans=0 write=0 hready=1 hout=1 hwdata=d3a5c719 cyc=0 stb=0 ack=0 datw=d3a5c719 count=1
POST edge=3 trans=0 write=0 hready=1 hout=1 hwdata=d3a5c719 cyc=0 stb=0 ack=0 datw=d3a5c719 count=1
```

The sink sampled **`0xd3a5c719` once at edge 2**, not the address-edge sentinel. `wb_cyc/stb` rose after address acceptance, were high when ACK was sampled, and fell after edge 2. `HREADYOUT` was high before edge 1, low while the request was outstanding, and high after the edge 2 response. Classification: `write_data_phase_payload_sampled_once`, a **positive bounded write-data phase observation**.

## Invalid IDLE with HWRITE high

In the second run, `HTRANS=IDLE`, `HWRITE=1`, and `HREADY=1` at every active edge. The independent AHB oracle expects no valid transfer, hence no Wishbone request, sink acceptance, or AHB completion. The sink still follows the presented Wishbone pins so an erroneous request is observable. No NONSEQ transfer is supplied in this run.

```text
PRE edge=0 trans=0 write=0 hready=0 hout=0 hwdata=00000000 cyc=0 stb=0 ack=0 datw=00000000 count=0
POST edge=0 trans=0 write=0 hready=0 hout=0 hwdata=00000000 cyc=0 stb=0 ack=0 datw=00000000 count=0
PRE edge=1 trans=0 write=1 hready=1 hout=1 hwdata=11223344 cyc=0 stb=0 ack=0 datw=11223344 count=0
POST edge=1 trans=0 write=1 hready=1 hout=0 hwdata=11223344 cyc=1 stb=1 ack=0 datw=11223344 count=0
PRE edge=2 trans=0 write=1 hready=1 hout=0 hwdata=11223344 cyc=1 stb=1 ack=1 datw=11223344 count=0
SINK edge=2 adr=00001084 we=1 sel=f data=11223344 ack=1
POST edge=2 trans=0 write=1 hready=1 hout=1 hwdata=11223344 cyc=0 stb=0 ack=0 datw=11223344 count=1
PRE edge=3 trans=0 write=1 hready=1 hout=1 hwdata=11223344 cyc=0 stb=0 ack=0 datw=11223344 count=1
POST edge=3 trans=0 write=1 hready=1 hout=0 hwdata=11223344 cyc=1 stb=1 ack=1 datw=11223344 count=1
```

Despite IDLE, `wb_cyc/stb` rose after edge 1, the sink accepted one response at edge 2, `HREADYOUT` rose after edge 2, and another request appeared after edge 3. Classification: `idle_invalid_request_and_completion`, a **negative bounded IDLE qualification**. The source predicate `(HTRANS[1] || HWRITE) && HREADY` admits this case; the edge trace confirms it dynamically. The pytest passes because it asserts these observed classifications, not because IDLE behavior is correct.

## Verification and limits

`python -m pytest -q -s tests/test_p4a_ahb_write_data_phase.py`: one passed, with one Verilator compile and two short runs. `python -m py_compile tests/test_p4a_ahb_write_data_phase.py` and `git diff --check` were run. This observation makes no full AHB, CPU ISA, production selection, new gate, P4-A closure, or CFG-02 claim. Both new files are left uncommitted for serial review.
