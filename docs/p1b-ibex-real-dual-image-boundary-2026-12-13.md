# P1-B: selected real Ibex Dual image and response boundary

The pinned `ibex_top` exposes distinct instruction and data request/grant/
response roles. The accepted Ibex overlay connects them to separate 32-bit
CORE and DATA Wishbone ports. The private SV validation harness renders two
independent `Memory` arrays for `second_memory=true`; the instruction and DATA
image paths are different. This establishes the selected harness topology,
not the core's internal physical RAM layout.

The selected CORE image has `LW x2,0(x0)` (`0x00002103`) at byte address 0,
then `SW x2,0x3c(x0)` and `JAL`. The separate DATA image has value 5 at byte
address 0. Thus a real CORE fetch and DATA read from the same address must
return different values. The expected DATA completion sequence is one read
`(0,5)` followed by one write `(0x3c,5)`. The source list is the accepted
65-file compile set in `cfg02-wrapper-ibex-main-actual-job.json`; all selected
paths were regular and unchanged from Ibex source revision
`19592a1fc7ba7e85427906cd4d86b8356b91a45d` before the run. Config,
overlay, top, harness and Verilator hashes, exact argv, image hashes, and
first-run result are in [the receipt](p1b-ibex-real-dual-first-run-2026-12-13.json).

The one focused Verilator build and run returned zero (8.622 and 0.005
seconds); pytest stopped at its protocol oracle after 8.73 seconds. The
validator returned `pass/runtime/smoke_only`, which is only a signature
classification. Independent pre-edge monitoring saw the CORE fetch at
address 0 return `0x00002103` at cycle 20, while DATA read address 0 returned
`0x00000005` at cycles 24 **and 26**. It saw the DATA signature write at
`0x3c` with data 5 and select `0xf` at cycles 30 **and 32**. All 245 sampled
edges and 245 completed CORE/DATA responses passed the held-field/ACK edge
monitor. The four DATA completions each matched one DATA `ACCEPTED_EVENT`;
the first mismatch against the independent two-operation plan is the second
DATA read at cycle 26. The run consumed 5,069,753 scratch bytes. The raw
stdout SHA-256 is
`635cf8238e717e60dc30a058bcd0dd48d6f492280e69ed4a20f5c2bf159eba03`.

The accepted overlay registers `core_ack`/`data_mem_ack` under
`PIPELINED_WISHBONE`, then maps each registered ACK to both the native grant
and response-valid input. The observed repeated request/ACK edges are
consistent with that mapping, but the exact repair needs a separate protocol
decision. This selected path **fails the one-response condition** despite its
signature marker. The final source test records the known duplicate-response
boundary; its corrected observer assertions were replayed against saved raw
stdout without a second HDL run.

There is also a separate selection blocker: the current raw-text
`dual_separate` role guard rejects this legal preprocessor-selected overlay's
final `data_mem_ack` port because it precedes a `` `endif `` line. The real run
therefore used explicit `second_memory=true` and distinct images without
claiming public `validation_backing=dual_separate` admission. P1-B remains
Open, the frozen checklist and 13 gate IDs are unchanged, and no production
overlay or harness source was edited.
