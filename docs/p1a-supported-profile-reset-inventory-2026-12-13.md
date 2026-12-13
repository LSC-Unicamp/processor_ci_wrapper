# P1-A supported profiles and selected simple AXI4 Single reset

This source and evidence inventory applies the unchanged frozen P1-A criteria
to the currently selected core-facing protocol paths. A generated adapter
with one passing fixture is a selected profile; it is not a declaration that
all variants of the bus name are supported.

| Core-facing path | Declared/measured subset | Remaining P1-A boundary |
| --- | --- | --- |
| Wishbone classic | The 32-bit non-pipelined profile has a clock-edge accepted/response reconciler, independent held-field and no-extra-write controls, immediate/delayed and reset evidence. | Pipelined or other timing variants need an explicit unsupported decision or separate evidence. |
| AHB-Lite | Selected 32-bit NONSEQ SINGLE SV/VHDL read–write–read delayed-ACK cases and pending read/write reset cancellation are measured with an independent Wishbone sink. | HREADY/HTRANS combinations, subword masks, same-cycle consecutive starts and non-SINGLE variants cannot inherit those receipts. Stalled INCR4 is a measured negative. |
| AXI4-Lite | Selected 32-bit true opt-in public Single/Dual SV/VHDL routes have channel-arrival, held response, masks, errors and selected reset receipts; direct 64-bit adapter probes are separate. | The public supported combination of channel orders, reset timing, alignment, sink cancellation and widths still needs one explicit capability decision. The direct 64-bit probe is not public 64-bit support. |
| Simple AXI4 | The authored `simple32-id4-onebeat-okay-v1` public profile selects 32-bit, ID4, one-beat success-response Single/Dual SV/VHDL adapters. Independent sinks cover delayed ACK, masks, alternating/consecutive selected operations and Dual cooperative reset cancellation. This checkpoint adds public Single pending-write cancellation followed by fresh read in each language. | Burst/LAST/error, wider widths and untagged late-ACK identity remain excluded. Other channel/reset orders and sink behavior need a supported-combination decision before broad closure. |
| F03x custom | Pinned grant/registered-ACK traces and selected GHDL signature simulation exist under the user's simulation-only disposition. | No general behavioral or ISA acceptance is inferred. |

## Selected Single reset evidence

The new [SV fixture](../tests/test_p1a_simple_sv_single_reset.py) and
[VHDL fixture](../tests/test_p1a_simple_vhdl_single_reset.py) render the
public `Single` true opt-in wrapper with exactly one selected adapter and the
exact authored `simple32-id4-onebeat-okay-v1` profile. Each generated core
offers one old `AW/W` write at `0x1000`, ID 1, WSTRB `B`, data `0x11223344`.
The independent Wishbone sink sees five stable request samples but withholds
ACK. Reset clears the request, cancels the sink timer, and leaves zero old
ACKs and no old B response. After a reset gap with no request/ACK/response,
the core issues one fresh AR read at `0x3000`, ID 3. The sink checks full read
SEL `F`, stable held fields, three request samples and exactly one ACK;
the core checks one all-good R response with `0xC0C0C0C0`, consumes it once
and rejects a duplicate. The VHDL core checks a two-cycle held R response;
the SV bench checks R at its later ready-low checkpoint. Both benches reject unsolicited requests;
the SV bench also counts unsolicited writes explicitly.

The [SV receipt](p1a-simple-sv-single-reset-receipt-2026-12-13.json) is
SHA-256 `0d1949f7225675c7a0a8b900b1b470de5da38e22dbc3c26b537a6c23c68f3bab`.
One Verilator `-j 1` build and one short simulation passed with exact marker
`old_aw=1 old_w=1 old_wb=5 old_ack=0 fresh_ar=1 fresh_wb=3 fresh_ack=1 fresh_r=1 unsolicited_write=0`.
The compile took 5.01 s at 399,184 KiB peak process RSS; its final recorded
scratch size was 922,470 bytes after simulation.

The first VHDL setup failed during GHDL analysis because the initial
testbench illegally selected `dut.Processor` hierarchically. Its
[first receipt](p1a-simple-vhdl-single-reset-first-receipt-2026-12-13.json)
is SHA-256 `d4d76237bdfd145ce89b2d1706eeef1851b9a2d684648fbe1c775e11d66425c5`;
no VHDL elaboration or simulation ran in that attempt. The corrected bench
uses its own Wishbone signals and a core process report for AXI counts.
The authorized targeted retry's [receipt](p1a-simple-vhdl-single-reset-receipt-2026-12-13.json)
is SHA-256 `1e95800ae0262d741f00ed1e56e6ae95bca546f611de31dfd80c4e23ad3599e0`.
One GHDL analysis, elaboration and 215 ns run passed; the core marker has
`ar=1 r=1 old_aw=1 old_w=1`, and the sink marker has
`old_wb=5 old_ack=0 fresh_wb=3 fresh_ack=1`. Stage peak RSS values were
7,412/9,084/12,348 KiB. Both focused pytest cases, source/render pins,
Python syntax and diff checks passed.

These receipts add one concrete reset/width/field combination through both
generated Single routes. They do not qualify noncooperative late ACKs or
all supported protocol variants. P1-A remains Open under the original row;
the checklist, ledger and gate count were not edited.
