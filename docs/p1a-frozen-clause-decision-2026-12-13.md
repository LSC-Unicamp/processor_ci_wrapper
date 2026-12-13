# P1-A frozen-clause decision

**Recommendation: close P1-A for the declared finite profiles after independent
review.** This applies the unchanged Phase 1 §1A and frozen ledger row to
selected core-facing capabilities, rather than to every variant sharing a
bus name. The coordinator owns the ledger status change.

| Path | Accepted evidence | Remaining original-clause boundary |
| --- | --- | --- |
| Classic Wishbone | Bounded 32-bit non-pipelined monitor reconciles four real accepted/response events, held fields and selected immediate/delayed/reset cases. | Pipelined and other timing or width variants are not qualified. |
| AHB-Lite | SV/VHDL direct NONSEQ SINGLE alternating read-write-read and pending reset checks; the public generated `ahb32-nonseq-single-okay-v1` Single profile passes delayed-ACK reads, pending-write reset/fresh byte writes and three-transfer read-write-read, with feedback, data, mask and accepted/completed counts checked. | Unprofiled generated AHB is compatibility output only: its measured early-withdrawal/IDLE-write faults make it **unqualified** for P1-A. SEQ/BUSY/IDLE, bursts, other widths, HRESP/error and broader HREADY stalls are excluded from the finite profile. |
| AXI4-Lite | Authored `lite32-serial-okay-cancel-v1` selects SV/VHDL Single/Dual; generated Single SV/VHDL pending-write reset/fresh-read and Dual SV/VHDL cooperative cancellation/recovery pass with independent sinks. Other selected fixtures cover channel order, masks, held responses and repeated traffic. | W-before-AW, same-role overlap, unaligned/wider operations, errors, burst/LAST and old untagged ACK after a new launch are excluded. Metadata does not validate arbitrary core traffic. |
| Simple AXI4 | Authored `simple32-id4-onebeat-okay-v1` selects SV/VHDL Single/Dual. Independent sinks cover selected alternating/consecutive traffic, full read SEL after partial writes, delayed ACK, held responses, masks, Single reset/fresh-read and Dual cooperative cancellation. | Burst/LAST, errors, wider widths, other channel combinations and untagged late ACK are outside the selected subset. |
| F03x custom | Pinned grant/registered-ACK timing and selected simulation remain under the user's simulation-only disposition. | No general custom protocol or ISA result follows. |

## Original three clauses

1. Per-port acceptance/completion, ordering, held fields and no unsolicited
   writes have selected independent-sink or real trace evidence for the
   bounded 32-bit classic profile, public AHB NONSEQ SINGLE and the finite
   selected AXI4-Lite/simple AXI4 subsets. The public AHB alternating pair
   checks three accepted and three completed operations in each HDL.
2. Masks, lane/address/width, consecutive/alternating and reset are checked
   within those declared 32-bit subsets. In particular, the public AHB
   halfword write at AHB `0x1006` maps to WB `0x1004`/SEL `C`; separate
   generated reset fixtures cancel an old write and complete a fresh byte
   write with SEL `2`. The selected AXI fixtures keep their own narrower
   source-pinned limits.
3. Unsupported variants are explicit in the profiles and table above. The
   public generation route preserves byte-identical legacy/unprofiled AHB,
   AXI4-Lite and simple AXI4 output for command compatibility; those outputs
   carry **no P1-A protocol qualification**. The generated build route only
   smoke validates and has no `protocol_pass` promotion. Model-free
   `--validate` accepts an existing wrapper without authored profile input;
   its directed workload result cannot infer a supported adapter profile.
   Only exact authored opt-in selected profiles can use the P1-A evidence,
   and their preflights reject conflicting capability requests before staging.

F03x remains under the user's separate simulation-only disposition; its
measurement is not a general protocol or ISA certification. Closure of this
one frozen gate does not close P1-C, P4-A, M1 or any cross-tool gate. No gate
ID, checklist item, historical receipt or frozen denominator changed here.
